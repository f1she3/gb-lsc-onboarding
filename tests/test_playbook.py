"""The playbook checks access to every host before it changes anything (docs/design.md, D7)."""

import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _plays() -> list[dict]:
    return yaml.safe_load((ROOT / "playbooks" / "onboard.yml").read_text())


def _task(play: dict, name: str) -> dict:
    matches = [task for task in play["tasks"] if task["name"] == name]
    assert len(matches) == 1, f"expected one task named {name!r}"
    return matches[0]


def test_access_is_checked_before_the_greenbone_side():
    access, onboard = _plays()
    assert access["hosts"] == onboard["hosts"]
    assert access["gather_facts"] is False
    assert _task(access, "SSH login")["ignore_unreachable"] is True
    assert _task(access, "Sudo")["become"] is True
    for name in ("Explain why the SSH login failed", "Explain why sudo failed"):
        message = _task(access, name)["ansible.builtin.fail"]["msg"]
        assert "Nothing was created in Greenbone" in message
    assert any("Greenbone side" in task["name"] for task in onboard["pre_tasks"])


def test_one_minimum_ansible_core_version():
    meta = yaml.safe_load((ROOT / "roles" / "scan_account" / "meta" / "main.yml").read_text())
    version = meta["galaxy_info"]["min_ansible_version"]
    dev = tomllib.loads((ROOT / "pyproject.toml").read_text())["dependency-groups"]["dev"]
    assert f"ansible-core>={version}" in dev
    check = _task(_plays()[0], "Ansible-core is recent enough")["ansible.builtin.assert"]
    assert f"version('{version}', '>=')" in check["that"]
