"""Exercise the README preview with real Ansible and gvm-script against a local fake gvmd."""

import configparser
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fake_gvmd import PASSWORD, USER, FakeGvmd, listening
from test_playbook import FAKE_ID, FAKE_SUDO

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "scenario",
    [
        "preview",
        "apply",
        "skip_preview",
        "skip_apply",
        "mixed",
        "host_failure",
        "preflight_failure",
        "bad_options",
        "bad_mode",
        "override_key",
    ],
)
def test_quickstart(tmp_path, scenario):
    inventory = tmp_path / "inventory.ini"
    inventory.write_text((ROOT / "examples/inventory.example.ini").read_text())
    if scenario == "mixed":
        inventory.write_text(inventory.read_text().replace("# db-01 ", "db-01 "))
    # The access check lets only root go on (docs/design.md, D7): a stand-in for sudo gives it.
    fake_root = tmp_path / "fake-root"
    fake_root.mkdir()
    (fake_root / "id").write_text(FAKE_ID.format(uid=0))
    sudo = tmp_path / "sudo"
    sudo.write_text(FAKE_SUDO.format(fake_root=fake_root))
    for stand_in in (fake_root / "id", sudo):
        stand_in.chmod(0o755)
    gvmd = FakeGvmd()
    bin_dir = Path(sys.executable).parent
    with listening(gvmd) as socket:
        config = tmp_path / "gvm-tools.conf.local"
        config.touch(mode=0o600)
        template = configparser.ConfigParser()
        template.read(ROOT / "examples/gvm-tools.conf.example")
        assert template["gmp"]["username"] == template["gmp"]["password"] == ""
        assert template["unixsocket"]["socketpath"] == "/run/gvmd/gvmd.sock"
        template["gmp"].update(username=USER, password=PASSWORD)
        template["unixsocket"]["socketpath"] = str(socket)
        with config.open("w") as stream:
            template.write(stream)
        if scenario == "bad_mode":
            config.chmod(0o644)
        extra = {"ansible_connection": "local", "ansible_become_exe": str(sudo)}
        if scenario == "override_key":
            extra["scan_account_pubkey"] = "ssh-rsa AAAAfictiveoverride"
        if scenario == "bad_options":
            extra["lsc_onboarding_gvm_options"] = ["--gmp-password=never-print-this"]
        # Exercise the relative paths exactly as the README uses them, away from local secrets.
        shutil.copy(ROOT / "ansible.cfg", tmp_path)
        for name in ("scripts", "playbooks", "roles"):
            shutil.copytree(ROOT / name, tmp_path / name)
        # Run the real controller without ever touching the workstation's SSH setup.
        tasks = tmp_path / "roles/scan_account/tasks"
        unmanaged_host = "web-01" if scenario.startswith("skip_") else "db-01"
        (tasks / "check.yml").write_text(
            f"- ansible.builtin.assert:\n    that: {scenario != 'preflight_failure'}\n"
            "- ansible.builtin.set_fact:\n"
            "    scan_account_check_result:\n"
            f"      unmanaged: \"{{{{ inventory_hostname == '{unmanaged_host}' }}}}\"\n"
        )
        (tasks / "main.yml").write_text(
            "- ansible.builtin.assert:\n    that:\n"
            "      - scan_account_pubkey.startswith('ssh-rsa ')\n"
            f"      - {scenario != 'host_failure'}\n"
        )
        if scenario in ("preview", "apply", "skip_preview", "skip_apply"):
            # The wrapper deliberately has no arbitrary extra-vars escape hatch.
            # Keep the test connection local via the temporary inventory instead.
            with inventory.open("a") as stream:
                stream.write(f"ansible_connection=local\nansible_become_exe={sudo}\n")
            action = scenario.removeprefix("skip_")
            command = [sys.executable, "scripts/onboard.py", action, "web-01"]
        else:
            command = [
                str(bin_dir / "ansible-playbook"),
                "-i",
                "inventory.ini",
                "playbooks/onboard.yml",
                "--diff",
                "-e",
                json.dumps(extra),
            ]
        run = subprocess.run(  # noqa: S603 - fixed arguments, fake gvmd and local connection
            command,
            cwd=tmp_path,
            env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "ANSIBLE_NOCOLOR": "1"},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    output = run.stdout + run.stderr
    assert "never-print-this" not in output and PASSWORD not in output
    if scenario.startswith("skip_"):
        assert run.returncode == 0 and not gvmd.commands, output
        assert "WARNING - Skipping web-01" in output
        assert "'gvmscan' already exists without an ownership record" in output
        assert "scan_account_user" in output and "changed=0" in output
        assert "Install the prepared public key" not in output
    elif scenario in ("bad_mode", "bad_options", "preflight_failure", "override_key"):
        assert run.returncode and not gvmd.commands, output
        if scenario == "bad_options":
            assert "reserved GMP option" in output
        if scenario == "bad_mode":
            assert "0600" in output
    elif scenario == "host_failure":
        assert run.returncode and gvmd.created() == ["credential"], output
    else:
        assert run.returncode == 0, output
        if scenario == "mixed":
            assert "WARNING - Skipping db-01" in output
            assert "WARNING - Skipping web-01" not in output
            assert "lsc-db-01" not in output
        for expected in ("192.0.2.10", "gvmscan", "198.51.100.5"):
            assert expected in output
        if scenario == "preview":
            assert "changed=0" in run.stdout
            assert gvmd.created() == []
            assert "target lsc-web-01: would create" in output
            assert "schedule lsc-daily-2000: would create" in output
        else:
            assert gvmd.created() == ["credential", "target", "schedule", "task"]
            assert gvmd.command("create_target").findtext("hosts") == "192.0.2.10"
            assert "task lsc-web-01 authenticated: created" in output
            assert "Hosts > Auth" in output
