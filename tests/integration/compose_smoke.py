"""Opt-in Compose check with only a fictive manager, fresh volume and no network."""

import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "controller", ROOT / "playbooks/action_plugins/lsc_greenbone.py"
)
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)


def smoke(root):
    compose = root / "compose.yaml"
    compose.write_text(
        "name: "
        + root.name.lower().replace("_", "-")
        + "\n"
        + """services:
  manager:
    image: registry.community.greenbone.net/community/gvm-tools
    network_mode: none
    entrypoint: [python3, /work/serve.py]
    volumes:
      - socket:/run/gvmd
      - ./serve.py:/work/serve.py:ro
      - ./fake_gvmd.py:/work/fake_gvmd.py:ro
    healthcheck:
      test: ["CMD", "test", "-S", "/run/gvmd/gvmd.sock"]
      interval: 1s
      timeout: 3s
      retries: 20
  gvm-tools:
    image: registry.community.greenbone.net/community/gvm-tools
    network_mode: none
    volumes:
      - socket:/run/gvmd
volumes:
  socket:
"""
    )
    (root / "serve.py").write_text("""import os
import signal
from fake_gvmd import FakeGvmd, listening

os.environ["TMPDIR"] = "/run/gvmd"
with listening(FakeGvmd()) as path:
    path.chmod(0o660)
    os.chown(path, 0, 1001)
    os.rename(path, "/run/gvmd/gvmd.sock")
    signal.pause()
""")
    shutil.copy(ROOT / "tests/fake_gvmd.py", root)
    (root / "scripts").mkdir()
    shutil.copy(ROOT / controller.SCRIPT, root / controller.SCRIPT)
    config = root / "gvm-tools.conf.local"
    config.touch(mode=0o600)
    config.write_text(
        "[gmp]\nusername=onboarder\npassword=fictive\n[unixsocket]\nsocketpath=/run/gvmd/gvmd.sock\n"
    )
    settings = {
        "lsc_onboarding_gvm_script": [
            "gvm-script",
            "--config",
            config.name,
            "socket",
            controller.SCRIPT,
        ],
        "lsc_onboarding_compose_file": str(compose),
        "lsc_onboarding_gvm_options": ["--timezone", "Europe/Berlin"],
    }
    args = {"host": "192.0.2.10", "name": "web-01", "login": "gvmscan", "port": 22}
    os.environ.pop("COMPOSE_PROJECT_NAME", None)
    cmd = ["docker", "compose", "-f", str(compose)]
    try:
        subprocess.run([*cmd, "up", "-d", "--wait", "manager"], check=True)  # noqa: S603
        preview = controller.run_gmp(root, settings, args, True)
        assert not preview["changed"] and not preview["public_key"]
        prepared = controller.run_gmp(root, settings, args, False)
        assert prepared["changed"]
        args["installed"] = prepared["public_key"]
        assert controller.run_gmp(root, settings, args, False)["changed"]
        assert not controller.run_gmp(root, settings, args, False)["changed"]
    finally:
        subprocess.run([*cmd, "down", "-v", "-t", "1"], check=True)  # noqa: S603


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lsc-test-") as directory:
        smoke(Path(directory).resolve())
