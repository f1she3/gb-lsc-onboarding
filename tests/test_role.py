"""Guards on roles/scan_account that need no Ansible run (docs/design.md, D3 and D4)."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles" / "scan_account"


def _tasks() -> list[dict]:
    tasks = yaml.safe_load((ROLE / "tasks" / "main.yml").read_text())
    return tasks + [child for task in tasks for child in task.get("block", [])]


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
    module = Mock(params={"user": "gvmscan", "source": "", "allow_any": False})
    with pytest.raises(ValueError, match="scan_account_source"):
        guard.check(module)


def test_key_file_belongs_to_root():
    copy = _task("in a file only root can change")["ansible.builtin.copy"]
    assert copy["dest"] == "{{ scan_account_keys_dir }}/{{ scan_account_user }}"
    assert (copy["owner"], copy["group"], copy["mode"]) == ("root", "root", "0644")
    dropin = (ROLE / "templates/scan_account.conf.j2").read_text()
    assert "AuthorizedKeysFile {{ scan_account_keys_dir }}/%u" in dropin
    assert _task("Record the local identity")["ansible.builtin.copy"]["owner"] == "root"


def test_sshd_dropin_is_key_only_without_forwarding_and_validated():
    copy = _task("Sshd rules")["ansible.builtin.template"]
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
        assert line in (ROLE / "templates" / copy["src"]).read_text()
    assert copy["validate"] == "{{ scan_account_sshd }} -t -f %s"


def test_scan_account_has_a_posix_shell_and_no_usable_password():
    user = _task("Scan account")["ansible.builtin.user"]
    assert user["shell"] == "/bin/bash"
    # "!" (password_lock) would make sshd refuse every login when UsePAM is off.
    assert user["password"] == "*"  # noqa: S105 - the no-password marker, not a secret
    assert "password_lock" not in user


spec = importlib.util.spec_from_file_location("guard", ROLE / "library/scan_account_check.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def test_missing_record_only_allows_a_skip_at_initial_preflight(tmp_path, monkeypatch):
    account = Mock(pw_uid=1001, pw_gid=1001, pw_dir="/home/gvmscan")
    monkeypatch.setattr(guard.pwd, "getpwnam", lambda _: account)
    monkeypatch.setattr(guard.grp, "getgrgid", lambda _: Mock(gr_name="gvmscan"))
    args = (Mock(), "gvmscan", tmp_path, tmp_path / "gvmscan.conf")
    with pytest.raises(guard.UnmanagedAccount):
        guard.identity(*args, "preflight")
    for phase in ("pre_install", "installed"):
        with pytest.raises(ValueError, match="Unmanaged account"):
            guard.identity(*args, phase)

    # A dangling symlink is an unsafe record, even when its target is absent.
    (tmp_path / ".gvmscan.owner").symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="Unsafe owner"):
        guard.identity(*args, "preflight")


@pytest.mark.parametrize(
    "source", ["*", "192.0.2.1,", "192.0.2.1/24", "192.0.2.1\n", "example.com"]
)
def test_scanner_sources_are_individual_addresses(source):
    with pytest.raises(ValueError):
        guard.check(Mock(params={"user": "gvmscan", "source": source}))


def test_policy_is_checked_for_each_address(tmp_path):
    module = Mock(
        params={"user": "gvmscan", "keys": "/etc/ssh/authorized_keys", "sshd": "/usr/sbin/sshd"}
    )
    settings = """authorizedkeysfile /etc/ssh/authorized_keys/%u
authenticationmethods publickey
pubkeyauthentication yes
authorizedkeyscommand none
trustedusercakeys none
passwordauthentication no
kbdinteractiveauthentication no
allowtcpforwarding no
allowagentforwarding no
allowstreamlocalforwarding no
x11forwarding no
permittunnel no"""
    module.run_command.side_effect = [
        (0, settings, ""),
        (
            0,
            settings.replace("allowstreamlocalforwarding no", "allowstreamlocalforwarding yes"),
            "",
        ),
    ]
    with pytest.raises(ValueError, match="allowstreamlocalforwarding for 192.0.2.2"):
        guard.effective(module, tmp_path / "sshd_config", ["192.0.2.1", "192.0.2.2"])
    assert module.run_command.call_count == 2
