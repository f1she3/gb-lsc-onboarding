"""Run the guided workflow as the disposable host's operator, with a simulated gvmd."""

import os
import pwd
import stat
import subprocess
from pathlib import Path

import pexpect
from fake_gvmd import KEY, PASSWORD, USER, FakeGvmd, listening

INVENTORY = Path("inventory.ini")
KEY_FILE = Path("/etc/ssh/authorized_keys/gvmscan")
POLICY = Path("/etc/ssh/sshd_config.d/gvmscan.conf")


def initialize(socket):
    prompts = [
        ("Stable inventory name", ""),
        ("Host IP address or DNS name", "192.0.2.10"),
        ("Your existing SSH login", "ops"),
        ("SSH port", ""),
        ("Scanner IP", "198.51.100.5"),
        ("Path to the running Compose file", "local"),
        ("Local gvmd socket path", str(socket)),
        ("Dedicated Greenbone username", USER),
    ]
    with pexpect.spawn("./onboard", ["init"], encoding="utf-8", timeout=30) as setup:
        for prompt, answer in prompts:
            setup.expect_exact(prompt)
            setup.sendline(answer)
        setup.expect_exact("Greenbone password")
        assert setup.waitnoecho(timeout=5)
        setup.sendline(PASSWORD)
        setup.expect(pexpect.EOF)
        assert PASSWORD not in setup.before
    assert setup.exitstatus == 0
    for path in (INVENTORY, Path("gvm-tools.conf.local")):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    # Keep every action inside this host. No init system runs in the image.
    with INVENTORY.open("a") as out:
        out.write("ansible_connection=local\nscan_account_sshd_service=\n")


def onboard(action):
    run = subprocess.run(  # noqa: S603 - fixed wrapper and example host
        ["./onboard", action, "web-01"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=120,
        check=False,
    )
    assert PASSWORD not in run.stdout
    assert run.returncode == 0, run.stdout
    assert "WARNING - Skipping" not in run.stdout
    return run.stdout


def main():
    if not Path("/.dockerenv").exists() or Path.cwd() != Path("/home/ops") or os.geteuid() == 0:
        raise RuntimeError("Run only inside the disposable acceptance image")
    manager = FakeGvmd()
    with listening(manager) as socket:
        initialize(socket)
        preview = onboard("preview")
        assert "target lsc-web-01: would create" in preview and "changed=0" in preview
        assert not manager.created() and not KEY_FILE.exists() and not POLICY.exists()

        applied = onboard("apply")
        assert "task lsc-web-01 authenticated: created" in applied
        assert manager.created() == ["credential", "target", "schedule", "task"]
        assert manager.command("create_target").findtext("hosts") == "192.0.2.10"
        assert KEY_FILE.read_text().strip() == f'from="198.51.100.5" {KEY}'
        assert "Match User gvmscan" in POLICY.read_text()
        identity = pwd.getpwnam("gvmscan")
        before = (KEY_FILE.stat().st_mtime_ns, POLICY.stat().st_mtime_ns)

        manager.commands.clear()
        rerun = onboard("apply")
        assert "changed=0" in rerun and "task lsc-web-01 authenticated: exists" in rerun
        assert not manager.created()
        assert identity == pwd.getpwnam("gvmscan")
        assert before == (KEY_FILE.stat().st_mtime_ns, POLICY.stat().st_mtime_ns)
    print("Guided setup, preview, first apply and unchanged rerun passed with simulated gvmd")


if __name__ == "__main__":
    main()
