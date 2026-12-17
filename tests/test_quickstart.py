"""Exercise the README preview with real Ansible and gvm-script against a local fake gvmd."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fake_gvmd import PASSWORD, USER, FakeGvmd, listening
from test_playbook import FAKE_ID, FAKE_SUDO

ROOT = Path(__file__).resolve().parents[1]


def test_preview_new_host(tmp_path):
    inventory = tmp_path / "inventory.ini"
    inventory.write_text((ROOT / "examples/inventory.example.ini").read_text())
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
        config.write_text(
            f"[gmp]\nusername = {USER}\npassword = {PASSWORD}\n"
            f"[unixsocket]\nsocketpath = {socket}\n"
        )
        # Exercise the relative paths exactly as the README uses them, away from local secrets.
        shutil.copy(ROOT / "ansible.cfg", tmp_path)
        for name in ("scripts", "playbooks", "roles"):
            shutil.copytree(ROOT / name, tmp_path / name)
        run = subprocess.run(  # noqa: S603 - fixed arguments, fake gvmd and local connection
            [
                str(bin_dir / "ansible-playbook"),
                "-i",
                "inventory.ini",
                "playbooks/onboard.yml",
                "--limit",
                "web-01",
                "--check",
                "--diff",
                "-e",
                json.dumps({"ansible_connection": "local", "ansible_become_exe": str(sudo)}),
            ],
            cwd=tmp_path,
            env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "ANSIBLE_NOCOLOR": "1"},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "changed=0" in run.stdout
    assert gvmd.created() == []
    assert "lsc-web-01" in gvmd.command("get_targets").get("filter")
    assert "lsc-daily-2000" in gvmd.command("get_schedules").get("filter")
