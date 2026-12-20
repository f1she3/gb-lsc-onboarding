"""Run gvm-script on the controller. Never return argv or raw tool errors to Ansible."""

import configparser
import hashlib
import os
import re
import stat
import subprocess
from pathlib import Path

from ansible.plugins.action import ActionBase

SCRIPT = "scripts/onboard-ssh-host.gmp.py"
DEFAULT_LAUNCH = ["gvm-script", "--config", "gvm-tools.conf.local", "socket", SCRIPT]
OPTIONS = {
    "--prefix",
    "--daily-at",
    "--timezone",
    "--observer",
    "--scan-config",
    "--port-list",
    "--scanner",
    "--alive-test",
}
STATUS = re.compile(r"(credential|target|schedule|task) [\w. -]+: (created|exists|would create)")
KEY = re.compile(r"(?:ssh-|ecdsa-)[\w.-]+ [A-Za-z0-9+/]+=*(?: [^\r\n]*)?")


class InputError(Exception):
    """Only public, fixed messages are safe to display."""


def check_config(path):
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise InputError(
                "Use a regular gvm-tools config owned by the controller user with mode 0600."
            )
        config = configparser.ConfigParser(default_section="main")
        with path.open(encoding="utf-8") as stream:
            config.read_file(stream)
        if (
            not config["gmp"]["username"]
            or config["gmp"]["username"].lower() == "admin"
            or not config["gmp"]["password"]
        ):
            raise InputError("Configure a dedicated GMP User and password in [gmp].")
    except (OSError, KeyError, ValueError, configparser.Error):
        raise InputError(
            "Check the gvm-tools config path and the [gmp] username and password."
        ) from None


def command(root, launch, options, compose):
    # A closed set of options also excludes gvm-tools abbreviations, --help and
    # playbook-owned arguments, including their --option=value spellings.
    if (
        not isinstance(launch, list)
        or len(launch) != 5
        or launch[:2] != ["gvm-script", "--config"]
        or launch[4] != SCRIPT
        or launch[3] not in ("socket", "tls", "ssh")
        or not isinstance(launch[2], str)
        or launch[2].startswith("-")
    ):
        raise InputError(
            "Use the example gvm-script command. Keep passwords in the config file only."
        )
    if not isinstance(options, list) or not all(isinstance(v, str) for v in options):
        raise InputError("Use a list of strings for lsc_onboarding_gvm_options.")
    pairs = iter(options)
    for option in pairs:
        name, sep, value = option.partition("=")
        if not sep:
            value = next(pairs, "")
        if name not in OPTIONS or not value or value.startswith("-"):
            raise InputError(
                "Invalid or reserved GMP option. Check lsc_onboarding_gvm_options in the README."
            )
    config = root / launch[2]
    check_config(config)
    if compose is None:
        return launch
    if launch[3] != "socket" or not isinstance(compose, str) or not (root / compose).is_file():
        raise InputError("Compose requires a compose.yaml file and the socket connection.")
    # Use the caller's UID for its 0600 file and the official image's gvm group
    # for the socket. -T keeps the two output streams separate.
    return [
        "docker",
        "compose",
        "-f",
        str(root / compose),
        "run",
        "--rm",
        "--no-deps",
        "-T",
        "--user",
        f"{os.geteuid()}:1001",
        "--workdir",
        "/gvm-tools",
        "--volume",
        f"{config}:/gvm-tools/gvm.conf:ro",
        "--volume",
        f"{root / SCRIPT}:/gvm-tools/onboard.gmp.py:ro",
        "--entrypoint",
        "gvm-script",
        "gvm-tools",
        "--config",
        "/gvm-tools/gvm.conf",
        "socket",
        "/gvm-tools/onboard.gmp.py",
    ]


def run_gmp(root, settings, args, check):
    options = settings.get("lsc_onboarding_gvm_options", [])
    argv = command(
        root,
        settings.get("lsc_onboarding_gvm_script", DEFAULT_LAUNCH),
        options,
        settings.get("lsc_onboarding_compose_file"),
    )
    name = args["name"]
    host = args["host"]
    login = args["login"]
    port = str(args["port"])
    if (
        not all(isinstance(v, str) and v and not v.startswith("-") for v in (name, host, login))
        or not port.isdecimal()
    ):
        raise InputError("Check the inventory name, host address, login and port.")
    argv = [*argv, name, host, "--login", login, "--ssh-port", port, *options]
    if check:
        argv.append("--dry-run")
    elif "installed" in args:
        argv.extend(
            ["--require-key-sha256", hashlib.sha256(args["installed"].encode()).hexdigest()]
        )
    else:
        argv.append("--credential-only")
    try:
        result = subprocess.run(  # noqa: S603 - fixed executable, validated argv, no shell
            argv,
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise InputError(
            "Could not run gvm-script. Check controller tools, paths and connectivity."
        ) from None
    lines = result.stderr.splitlines()
    if result.returncode:
        # Never forward a traceback, config parser error or Compose diagnostics.
        problem = next(
            (line for line in lines if line.startswith(f"onboard-ssh-host: {name}: ")), None
        )
        raise InputError(
            problem
            or "Greenbone request failed. Check config, options, permissions and connectivity."
        )
    key = result.stdout.strip()
    if (key or not check) and not KEY.fullmatch(key):
        raise InputError("Expected one SSH public key from Greenbone. Check the credential.")
    if "installed" in args and args["installed"] != key:
        raise InputError("The installed key changed. Review the credential and rerun.")
    summary = [line for line in lines if STATUS.fullmatch(line) or line.startswith("note: ")]
    return dict(
        changed=any(line.endswith(": created") for line in summary), public_key=key, summary=summary
    )


class ActionModule(ActionBase):
    TRANSFERS_FILES = False
    _requires_connection = False

    def run(self, tmp=None, task_vars=None):
        result = super().run(tmp, task_vars)
        try:
            result.update(
                run_gmp(
                    Path(task_vars["playbook_dir"]).parent,
                    task_vars,
                    self._task.args,
                    self._task.check_mode,
                )
            )
        except InputError as error:
            result.update(failed=True, msg=str(error))
        return result
