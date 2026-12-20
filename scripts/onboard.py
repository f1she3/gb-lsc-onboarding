# SPDX-FileCopyrightText: 2026 f1she3
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Set up daily authenticated Greenbone scans for one Linux host."""

import argparse
import configparser
import getpass
import json
import os
import re
import subprocess
import sys
import warnings
from contextlib import ExitStack
from ipaddress import ip_address
from pathlib import Path

INVENTORY = Path("inventory.ini")
CONFIG = Path("gvm-tools.conf.local")
EXAMPLES = Path("examples")


def ask(label, default=""):
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(f"{label}{suffix}: ").strip() or default
        if value and value.isprintable() and "{" not in value:
            return value
        print("Enter a value on one line without template expressions.")


def host_name(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", name) or name in {
        "all",
        "ungrouped",
        "scan_targets",
        "localhost",
    }:
        raise ValueError(
            "Choose one inventory name such as web-01, without groups or patterns."
        )
    return name


def address(value, *, dns=False):
    try:
        ip = ip_address(value)
    except ValueError:
        label = r"[A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?"
        if (
            dns
            and len(value) <= 253
            and re.fullmatch(rf"{label}(\.{label})*", value)
            and not re.fullmatch(r"[\d-]+", value.rsplit(".", 1)[-1])
        ):
            return value
    else:
        if not ip.is_unspecified and "%" not in value:
            return str(ip)
    raise ValueError(
        "Enter one host address." if dns else "Enter one scanner IP address."
    )


def inventory_text(name, host, user, port, source, compose):
    lines = [
        "[scan_targets]",
        f"{name} ansible_host={host} ansible_user={user} ansible_port={port}",
        "",
        "[scan_targets:vars]",
        f"scan_account_source={source}",
    ]
    if compose:
        lines.append(f"lsc_onboarding_compose_file={compose}")
    lines.append(
        'lsc_onboarding_gvm_options=["--daily-at", "20:00", "--timezone", "Europe/Berlin"]'
    )
    return "\n".join(lines) + "\n"


def private_file(path):
    # Exclusive creation also rejects dangling symlinks. Never chmod a user's file.
    return open(
        path,
        "x",
        encoding="utf-8",
        opener=lambda name, flags: os.open(name, flags, 0o600),
    )


def initialize():
    for path in (INVENTORY, CONFIG):
        if os.path.lexists(path):
            raise ValueError(
                f"{path} already exists. Edit your local files or use ./onboard preview HOST."
            )
    print("Set up one Linux host. This only creates local files.")
    name = host_name(ask("Stable inventory name", "web-01"))
    host = address(ask("Host IP address or DNS name"), dns=True)
    user = ask("Your existing SSH login with sudo")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9._-]*", user) or user == "gvmscan":
        raise ValueError("Use your own SSH login, separate from gvmscan.")
    port = ask("SSH port", "22")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("The SSH port must be between 1 and 65535.")
    source = address(ask("Scanner IP as seen by this host"))
    compose = ask("Path to the running Compose file, or type local for a direct socket")
    config = configparser.ConfigParser()
    with (EXAMPLES / "gvm-tools.conf.example").open(encoding="utf-8") as template:
        config.read_file(template)
    if compose == "local":
        compose = None
        socket = ask("Local gvmd socket path", config["unixsocket"]["socketpath"])
        config["unixsocket"]["socketpath"] = socket.replace("%", "%%")
    else:
        compose = Path(compose).expanduser().absolute()
        if not compose.is_file() or any(c in str(compose) for c in "#;\n\r{"):
            raise ValueError("Use an existing Compose file with a plain path.")
    inventory = inventory_text(name, host, user, int(port), source, compose)
    username = ask("Dedicated Greenbone username (User role)")
    if username.lower() == "admin":
        raise ValueError("Create a dedicated Greenbone account with the User role.")
    with warnings.catch_warnings():
        # getpass normally falls back to echoing input without a terminal.
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass(
            "Greenbone password (saved in gvm-tools.conf.local): "
        )
    if (
        not password
        or password.strip() != password
        or "\n" in password
        or "\r" in password
    ):
        raise ValueError(
            "Enter a non-empty password without surrounding spaces or line breaks."
        )
    config["gmp"]["username"] = username.replace("%", "%%")
    config["gmp"]["password"] = password.replace("%", "%%")
    # Remove only files created by this invocation if either write fails.
    with ExitStack() as cleanup:
        with private_file(INVENTORY) as stream:
            cleanup.callback(INVENTORY.unlink)
            stream.write(inventory)
        with private_file(CONFIG) as credentials:
            cleanup.callback(CONFIG.unlink)
            config.write(credentials)
        cleanup.pop_all()
    print(f"Created {INVENTORY} and {CONFIG} for {name}.")
    print(
        f"Daily at 20:00 Europe/Berlin. Edit {INVENTORY} to change this before applying."
    )
    print(f"Next, verify the host fingerprint and run ./onboard preview {name}")


def play(args):
    name = host_name(args.host)
    if not INVENTORY.is_file():
        raise ValueError("Missing inventory.ini. Run ./onboard init first.")
    # Ansible accepts groups as limits and can exit successfully on an empty
    # selection. Require an exact host before invoking the playbook.
    inventory_args = ["-i", str(INVENTORY)]
    listing = subprocess.run(  # noqa: S603 - fixed Ansible command and local inventory
        ["ansible-inventory", *inventory_args, "--list"],  # noqa: S607
        capture_output=True,
        check=False,
    )
    if listing.returncode:
        raise ValueError(
            "Ansible could not read inventory.ini. Check the inventory syntax."
        )
    groups = json.loads(listing.stdout)
    if name in groups or name not in groups.get("scan_targets", {}).get("hosts", []):
        raise ValueError(
            f"Choose one host listed under [scan_targets] in {INVENTORY}. "
            "Use the name at the start of the line, such as web-01."
        )
    command = [
        "ansible-playbook",
        *inventory_args,
        "playbooks/onboard.yml",
        "--limit",
        name,
    ]
    if args.action == "preview":
        command.extend(["--check", "--diff"])
    if args.ssh_password:
        command.append("-k")
    if args.sudo_password:
        command.append("-K")
    os.execvp(command[0], command)  # noqa: S606 - inherit Ansible prompts and exit status


def main():
    parser = argparse.ArgumentParser(
        prog="./onboard",
        description=__doc__,
        allow_abbrev=False,
        epilog=(
            "Start with ./onboard init, then run ./onboard preview web-01. "
            "Review the proposed changes before running ./onboard apply web-01. "
            "Replace web-01 with your inventory name."
        ),
    )
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser(
        "init", help="create local files interactively without connecting to hosts"
    )
    for action, help_text in (
        ("preview", "check one host without applying changes"),
        ("apply", "configure one host and schedule its scan"),
    ):
        cmd = actions.add_parser(
            action,
            help=help_text,
            description=help_text.capitalize() + ".",
            allow_abbrev=False,
        )
        cmd.add_argument("host", help="one inventory name, for example web-01")
        cmd.add_argument(
            "-k", action="store_true", dest="ssh_password", help="ask for SSH password"
        )
        cmd.add_argument(
            "-K",
            action="store_true",
            dest="sudo_password",
            help="ask for sudo password",
        )
    args = parser.parse_args()
    try:
        if os.geteuid() == 0:
            raise ValueError("Run as a non-root controller user.")
        if args.action == "init":
            initialize()
        else:
            play(args)
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        sys.exit("Setup cancelled. Run ./onboard init in an interactive terminal.")
    except (ValueError, OSError) as error:
        sys.exit(f"onboard: {error}")


if __name__ == "__main__":
    main()
