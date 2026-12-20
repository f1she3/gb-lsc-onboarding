"""Guided setup and delegation to the existing one-host playbook."""

import importlib.util
import json
import os
import shutil
import stat
import sys
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest
from gvmtools.config import Config

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("onboard", ROOT / "scripts/onboard.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(ROOT / "examples", tmp_path / "examples")
    return tmp_path


def init(monkeypatch, answers):
    prompts = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(prompts))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "fictive%value")
    cli.initialize()


@pytest.mark.parametrize("compose", [True, False])
def test_init_writes_private_files_and_no_credentials_in_inventory(
    project, monkeypatch, capsys, compose
):
    compose_path = project / "example compose.yaml"
    compose_path.touch()
    connection = [str(compose_path)] if compose else ["local", "/run/example/gvmd.sock"]
    init(monkeypatch, ["", "192.0.2.10", "ops", "", "198.51.100.5", *connection, "onboarder"])
    config = Config()
    config.load(cli.CONFIG)
    assert config.get("gmp", "username") == "onboarder"
    assert config.get("gmp", "password") == "fictive%value"
    expected_socket = "/run/gvmd/gvmd.sock" if compose else "/run/example/gvmd.sock"
    assert config.get("unixsocket", "socketpath") == expected_socket
    for path in (cli.INVENTORY, cli.CONFIG):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    inventory = cli.INVENTORY.read_text()
    assert "web-01 ansible_host=192.0.2.10 ansible_user=ops ansible_port=22" in inventory
    assert "scan_account_source=198.51.100.5" in inventory
    assert ("lsc_onboarding_compose_file=" in inventory) == compose
    assert "onboarder" not in inventory
    output = capsys.readouterr()
    assert "fictive" not in inventory + output.out + output.err
    assert "preview web-01" in output.out


@pytest.mark.parametrize("existing", [cli.CONFIG, cli.INVENTORY])
def test_init_refuses_existing_file(project, existing):
    existing.write_text("original")
    with pytest.raises(ValueError, match="already exists"):
        cli.initialize()
    assert existing.read_text() == "original"
    assert {path.name for path in project.iterdir()} == {"examples", existing.name}


def test_init_refuses_an_existing_symlink(project):
    destination = project / "unused"
    cli.CONFIG.symlink_to(destination)
    with pytest.raises(ValueError, match="already exists"):
        cli.initialize()
    assert not destination.exists() and not cli.INVENTORY.exists()


@pytest.mark.parametrize(
    "answers",
    [
        ["all"],
        ["web-01", "192.0.2.1/24"],
        ["web-01", "web-01.example.com", "ops ansible_connection=local"],
        ["web-01", "192.0.2.10", "ops", "0"],
        ["web-01", "192.0.2.10", "ops", "22", "*"],
        ["web-01", "192.0.2.10", "ops", "22", "198.51.100.5", "missing.yaml"],
        ["web-01", "192.0.2.10", "ops", "22", "198.51.100.5", "local", "", "admin"],
    ],
)
def test_invalid_answers_leave_no_files(monkeypatch, answers):
    with pytest.raises(ValueError):
        init(monkeypatch, answers)
    assert not cli.CONFIG.exists() and not cli.INVENTORY.exists()


def test_interrupted_write_cleans_up(monkeypatch):
    monkeypatch.setattr(cli.configparser.ConfigParser, "write", Mock(side_effect=OSError))
    with pytest.raises(OSError):
        init(
            monkeypatch,
            ["web-01", "192.0.2.10", "ops", "22", "198.51.100.5", "local", "", "onboarder"],
        )
    assert not cli.CONFIG.exists() and not cli.INVENTORY.exists()


@pytest.mark.parametrize("mode", ["preview", "apply"])
@pytest.mark.parametrize("name", ["web-01", "office", "*", "all", "missing", "web-01,other"])
def test_only_one_known_host_can_be_selected(monkeypatch, mode, name):
    cli.INVENTORY.touch()
    groups = {"scan_targets": {"hosts": ["web-01", "office"]}, "office": {"hosts": ["web-01"]}}
    monkeypatch.setattr(
        cli.subprocess, "run", Mock(return_value=CompletedProcess([], 0, json.dumps(groups)))
    )
    execute = Mock()
    monkeypatch.setattr(os, "execvp", execute)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(sys, "argv", ["onboard", mode, name, "-k", "-K"])
    if name != "web-01":
        with pytest.raises(SystemExit):
            cli.main()
        execute.assert_not_called()
        return
    cli.main()
    flags = ["--check", "--diff"] if mode == "preview" else []
    execute.assert_called_once_with(
        "ansible-playbook",
        [
            "ansible-playbook",
            "-i",
            "inventory.ini",
            "playbooks/onboard.yml",
            "--limit",
            name,
            *flags,
            "-k",
            "-K",
        ],
    )


def test_help_matches_readme_workflow(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["onboard", "--help"])
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 0
    help_text = " ".join(capsys.readouterr().out.split())
    readme = (ROOT / "README.md").read_text()
    for command in ("./onboard init", "./onboard preview web-01", "./onboard apply web-01"):
        assert command in help_text
        assert f"\n{command}\n" in readme
