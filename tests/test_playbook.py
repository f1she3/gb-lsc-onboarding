"""The access check lets only hosts Ansible can log in to, as root, reach the onboarding play
(docs/design.md, D7). The playbook runs here for real, offline, against local stand-ins."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]

# Stand-in for sudo: drops sudo's options and runs the command as the current user. Becoming root,
# it puts first in PATH an `id` that answers uid 0; becoming anyone else, it does not.
FAKE_SUDO = """#!/bin/sh
user=root
while [ $# -gt 0 ]; do
  case "$1" in
    -u|-p) [ "$1" = -u ] && user=$2; shift 2 ;;
    -*) shift ;;
    *) break ;;
  esac
done
[ "$user" = root ] && PATH="{fake_root}:$PATH" && export PATH
exec "$@"
"""
# Stand-in for sudo refusing an account, with sudo's message.
FAKE_SUDO_REFUSING = """#!/bin/sh
echo "$(/usr/bin/id -un) is not in the sudoers file."
exit 1
"""
FAKE_ID = """#!/bin/sh
if [ "$1" = -u ]; then echo {uid}; else exec /usr/bin/id "$@"; fi
"""

# Host: (inventory variables, what its explanation says, or None when it must go on).
HOSTS = {
    "root-ok": ({}, None),
    "become-off": ({"ansible_become": False}, "not as root"),
    "become-user": ({"ansible_become_user": "nobody"}, "ansible_become_user"),
    "sudo-refused": ({"ansible_become_exe": "{refusing}"}, "cannot use sudo"),
    # The login check must not use sudo, even when the inventory asks for it everywhere.
    "become-inherited": (
        {"ansible_become": True, "ansible_become_exe": "{refusing}"},
        "cannot use sudo",
    ),
    "unreachable": (
        {"ansible_connection": "ssh", "ansible_host": "127.0.0.1", "ansible_port": "{port}"},
        "did not answer",
    ),
}


def _script(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _run_playbook(tmp_path: Path, check: bool) -> tuple[set[str], dict[str, str], str]:
    fake_root, fake_user = tmp_path / "fake-root", tmp_path / "fake-user"
    fake_root.mkdir()
    fake_user.mkdir()
    _script(fake_root / "id", FAKE_ID.format(uid=0))
    _script(fake_user / "id", FAKE_ID.format(uid=1000))
    sudo = _script(tmp_path / "sudo", FAKE_SUDO.format(fake_root=fake_root))
    refusing = _script(tmp_path / "sudo-refusing", FAKE_SUDO_REFUSING)
    reached = tmp_path / "greenbone-side.log"
    fields = {"refusing": str(refusing), "port": str(_closed_port())}
    hosts = {
        name: {
            key: value.format(**fields) if isinstance(value, str) else value
            for key, value in variables.items()
        }
        for name, (variables, _) in HOSTS.items()
    }
    # Isolate access checks. The host preflight records which hosts arrive and
    # deliberately fails before any Greenbone request or real account operation.
    shutil.copytree(ROOT / "playbooks", tmp_path / "playbooks")
    shutil.copytree(ROOT / "roles", tmp_path / "roles")
    shutil.copy(ROOT / "ansible.cfg", tmp_path)
    (tmp_path / "roles/scan_account/tasks/preflight.yml").write_text(
        yaml.safe_dump(
            [
                {
                    "name": "Record hosts reaching preflight",
                    "ansible.builtin.command": {
                        "argv": [
                            "sh",
                            "-c",
                            f'echo "$1" >> {reached}',
                            "preflight",
                            "{{ inventory_hostname }}",
                        ]
                    },
                    "check_mode": False,
                },
                {"name": "End this host at preflight", "ansible.builtin.meta": "end_host"},
            ]
        )
    )
    group_vars = {
        "ansible_connection": "local",
        "ansible_python_interpreter": sys.executable,
        "ansible_become_exe": str(sudo),
        "scan_account_source": "192.0.2.50",
    }
    inventory = tmp_path / "inventory.yml"
    inventory.write_text(yaml.safe_dump({"scan_targets": {"hosts": hosts, "vars": group_vars}}))
    env = {
        **os.environ,
        "PATH": f"{fake_user}:{os.environ['PATH']}",
        "ANSIBLE_CONFIG": str(tmp_path / "ansible.cfg"),
        "ANSIBLE_HOME": str(tmp_path / "ansible-home"),
        "ANSIBLE_LOCAL_TEMP": str(tmp_path / "local-tmp"),
        "ANSIBLE_REMOTE_TMP": str(tmp_path / "remote-tmp"),
        "ANSIBLE_SSH_ARGS": "-o ControlMaster=no -o ControlPath=none -o BatchMode=yes",
        "ANSIBLE_NOCOLOR": "1",
        "ANSIBLE_STDOUT_CALLBACK": "default",
        "ANSIBLE_RETRY_FILES_ENABLED": "0",
    }
    command = [str(Path(sys.executable).with_name("ansible-playbook")), "-i", str(inventory)]
    command += ["playbooks/onboard.yml", *(["--check"] if check else [])]
    run = subprocess.run(  # noqa: S603  (fixed command, test inventory)
        command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300, check=False
    )
    explained = {}
    for line in run.stdout.splitlines():
        failure = re.match(r"^fatal: \[([^\]]+)\]: FAILED! => (\{.*\})$", line)
        if failure and "Nothing was created in Greenbone" in line:
            explained[failure.group(1)] = json.loads(failure.group(2))["msg"]
    names = set(reached.read_text().split()) if reached.exists() else set()
    return names, explained, run.stdout


@pytest.mark.parametrize("check", [False, True], ids=["normal", "check"])
def test_only_hosts_with_root_access_reach_the_onboarding_play(tmp_path, check):
    reached, explained, output = _run_playbook(tmp_path, check)
    expected = {name for name, (_, reason) in HOSTS.items() if reason is None}
    assert reached == expected, output[-3000:]
    for name, (_, reason) in HOSTS.items():
        if reason is not None:
            assert reason in explained.get(name, ""), f"{name}: {explained.get(name)}"


def test_one_minimum_ansible_core_version():
    meta = yaml.safe_load((ROOT / "roles" / "scan_account" / "meta" / "main.yml").read_text())
    version = meta["galaxy_info"]["min_ansible_version"]
    dev = tomllib.loads((ROOT / "pyproject.toml").read_text())["dependency-groups"]["dev"]
    assert f"ansible-core>={version}" in dev
    plays = yaml.safe_load((ROOT / "playbooks" / "onboard.yml").read_text())
    check = next(t for t in plays[0]["tasks"] if t["name"] == "Ansible-core is recent enough")
    assert f"version('{version}', '>=')" in check["ansible.builtin.assert"]["that"]
