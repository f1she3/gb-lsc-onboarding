"""Controller policy, including unexpected output from gvm-tools."""

import importlib.util
import os
from pathlib import Path
from subprocess import CompletedProcess

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "controller", ROOT / "playbooks/action_plugins/lsc_greenbone.py"
)
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)
LAUNCH = ["gvm-script", "--config", "gvm-tools.conf.local", "socket", controller.SCRIPT]


@pytest.fixture
def config(tmp_path):
    path = tmp_path / LAUNCH[2]
    path.write_text("[gmp]\nusername=onboarder\npassword=fictive\n")
    path.chmod(0o600)
    return path


@pytest.mark.parametrize(
    "options",
    [
        ["--ssh-port=2222"],
        ["--login", "other"],
        ["--dry-run"],
        ["--credential-only"],
        ["--require-key-sha256", "00"],
        ["--gmp-password", "fictive"],
        ["--gmp-p=fictive"],
        ["--help"],
        ["--prefix", "--help"],
        ["--config=elsewhere"],
        ["--daily-at"],
    ],
)
def test_reserved_or_invalid_options_are_refused(config, options):
    with pytest.raises(controller.InputError, match="reserved"):
        controller.command(config.parent, LAUNCH, options, None)


def test_refuse_password_in_launch(config):
    for option in (["--gmp-password", "fictive"], ["--gmp-password=fictive"]):
        with pytest.raises(controller.InputError, match="passwords") as exc:
            controller.command(config.parent, LAUNCH[:3] + option + LAUNCH[3:], [], None)
        assert "fictive" not in str(exc.value)


def test_refuse_config_symlink_and_wrong_owner(config, monkeypatch):
    symlink = config.parent / "symlink"
    symlink.symlink_to(config)
    with pytest.raises(controller.InputError, match="0600"):
        controller.check_config(symlink)
    other_uid = os.geteuid() + 1
    monkeypatch.setattr(controller.os, "geteuid", lambda: other_uid)
    with pytest.raises(controller.InputError, match="0600"):
        controller.check_config(config)


@pytest.mark.parametrize(
    "text", ["[gmp]\nusername=admin\npassword=fictive", "[gmp]\nusername=onboarder", "fictive"]
)
def test_no_config_contents_in_error(config, text):
    config.write_text(text)
    with pytest.raises(controller.InputError) as exc:
        controller.check_config(config)
    assert "fictive" not in str(exc.value)


def test_compose_uses_read_only_mounts_and_separate_streams(config):
    compose = config.parent / "compose.yaml"
    compose.touch()
    cmd = controller.command(config.parent, LAUNCH, ["--timezone=UTC"], str(compose))
    assert cmd[:5] == ["docker", "compose", "-f", str(compose), "run"]
    assert "-T" in cmd and "--no-deps" in cmd
    assert sum(arg.endswith(":ro") for arg in cmd) == 2
    assert "fictive" not in str(cmd)


@pytest.mark.parametrize(
    ("rc", "output"), [(0, ""), (0, "ssh-rsa AAAA\nssh-rsa BBBB"), (1, "fictive")]
)
def test_invalid_result_never_succeeds_or_exposes_diagnostics(config, monkeypatch, rc, output):
    monkeypatch.setattr(
        controller.subprocess, "run", lambda *_a, **_kw: CompletedProcess([], rc, output, "fictive")
    )
    with pytest.raises(controller.InputError) as exc:
        controller.run_gmp(
            config.parent,
            {"lsc_onboarding_gvm_script": LAUNCH},
            {"host": "192.0.2.1", "name": "web-01", "port": 22, "login": "gvmscan"},
            False,
        )
    assert "fictive" not in str(exc.value)
