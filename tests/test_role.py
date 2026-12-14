"""Guards on roles/scan_account that need no Ansible run (docs/design.md, D3 and D4)."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "scan_account"


def _tasks() -> list[dict]:
    return yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())


def _task(name_part: str) -> dict:
    matches = [task for task in _tasks() if name_part in task.get("name", "")]
    assert len(matches) == 1, f"expected one task named like {name_part!r}"
    return matches[0]


def test_settings_live_in_defaults_only():
    # Role vars outrank the inventory and would silently drop its values.
    assert not (ROLE / "vars").exists()
    defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
    assert all(name.startswith("scan_account_") for name in defaults)


def test_from_restriction_is_required_by_default():
    defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
    assert defaults["scan_account_allow_any_source"] is False
    inputs = _task("Inputs are complete")["ansible.builtin.assert"]["that"]
    assert "scan_account_source | length > 0 or scan_account_allow_any_source | bool" in inputs


def test_key_file_belongs_to_root():
    copy = _task("in a file only root can change")["ansible.builtin.copy"]
    assert copy["dest"] == "{{ scan_account_keys_dir }}/{{ scan_account_user }}"
    assert (copy["owner"], copy["group"], copy["mode"]) == ("root", "root", "0644")
    dropin = _task("Sshd rules")["ansible.builtin.copy"]["content"]
    assert "AuthorizedKeysFile {{ scan_account_keys_dir }}/%u" in dropin
    assert "state" in _task("No key file the scan account can edit")["ansible.builtin.file"]


def test_sshd_dropin_is_key_only_without_forwarding_and_validated():
    copy = _task("Sshd rules")["ansible.builtin.copy"]
    for line in (
        "AuthenticationMethods publickey",
        "PasswordAuthentication no",
        "KbdInteractiveAuthentication no",
        "AllowTcpForwarding no",
        "AllowAgentForwarding no",
        "AllowStreamLocalForwarding no",
        "X11Forwarding no",
        "PermitTunnel no",
    ):
        assert line in copy["content"]
    assert copy["validate"] == "{{ scan_account_sshd }} -t -f %s"


def test_scan_account_has_a_posix_shell_and_no_usable_password():
    user = _task("Scan account")["ansible.builtin.user"]
    assert user["shell"] == "/bin/bash"
    # "!" (password_lock) would make sshd refuse every login when UsePAM is off.
    assert user["password"] == "*"  # noqa: S105 - the no-password marker, not a secret
    assert "password_lock" not in user
    assert "groups" not in user
