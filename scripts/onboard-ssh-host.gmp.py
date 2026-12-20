# SPDX-FileCopyrightText: 2026 f1she3
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create what a daily authenticated scan of one host needs, and print its public key.

Run it with gvm-script, as a dedicated gvmd user with the User role, never admin:

    gvm-script --config <gvm-tools.conf> socket onboard-ssh-host.gmp.py <name> <host>
        [--dry-run | --credential-only | --require-key-sha256 HEX]
        [--prefix lsc] [--login gvmscan] [--ssh-port 22]
        [--daily-at 20:00] [--timezone UTC] [--observer USER]...
        [--scan-config "Full and fast"] [--port-list "All IANA assigned TCP"]
        [--scanner "OpenVAS Default"] [--alive-test "Consider Alive"]

Options go after <name> and <host>: gvm-script parses the command line first, and takes the
value of an option placed before them for the name.

Contract:

- It creates a credential (username + SSH key, without a private key, so gvmd generates the
  pair), a target for the one host, a daily schedule shared by every host scanned at that
  time, and a task. Object names derive from <name> and --prefix, so a rerun finds them.
- It never modifies or deletes anything: an object that exists is reused as it is. One that
  conflicts (another host, login, credential, port or target) stops the run with a message,
  before anything is created.
- stdout carries the public key and nothing else; stderr carries one line per object,
  "<kind> <object name>: created | exists | would create", and messages for the operator.
- --dry-run only looks up. It prints the public key if the credential already exists.
- --credential-only checks conflicts and prepares only the credential. Install the key,
  then pass its SHA-256 hex digest (one normalized line without a newline) with
  --require-key-sha256 to finish. A changed or missing credential stops the run.
- No private key is ever read, sent or printed.
"""

import hashlib
import re
import sys
from argparse import ArgumentParser, ArgumentTypeError, Namespace
from collections.abc import Callable
from datetime import UTC, date, datetime, time
from ipaddress import ip_address
from xml.etree.ElementTree import Element
from zoneinfo import ZoneInfo

from gvm.errors import GvmError
from gvm.protocols.gmp import Gmp
from gvm.protocols.gmp.requests.v224 import AliveTest

COMMENT = "created by onboard-ssh-host.gmp.py"


class OnboardError(Exception):
    """Something the operator has to fix. The message says what, and how."""


def _name(value: str) -> str:
    """An inventory name, used as it is in object names: full domain names are fine."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", value):
        raise ArgumentTypeError(
            f"{value!r}: letters, digits, dots, dashes and underscores only"
        )
    return value


def _single_host(value: str) -> str:
    """One IP address or host name. Never a range, a list or a network: gvmd would scan it all."""
    try:
        address = ip_address(value)
    except ValueError:
        label = r"[A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?"
        is_name = len(value) <= 253 and re.fullmatch(rf"{label}(\.{label})*", value)
        # A last label of digits and dashes is an address or a range, never a host name.
        if is_name and not re.fullmatch(r"[\d-]+", value.rsplit(".", 1)[-1]):
            return value.lower()
    else:
        if getattr(address, "scope_id", None) is None:
            return str(address)
    raise ArgumentTypeError(
        f"{value!r}: one IP address or host name, not a range or a network"
    )


def _port(value: str) -> int:
    if not (value.isdecimal() and 0 < int(value) < 65536):
        raise ArgumentTypeError(f"{value!r}: a port, from 1 to 65535")
    return int(value)


def _clock(value: str) -> time:
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise ArgumentTypeError(f"{value!r}: HH:MM, for example 20:00") from None


def _zone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (KeyError, ValueError, OSError):
        raise ArgumentTypeError(
            f"{value!r}: an IANA time zone, for example Europe/Berlin"
        ) from None
    return value


def parse_arguments(arguments: list[str]) -> Namespace:
    parser = ArgumentParser(
        prog="onboard-ssh-host.gmp.py",
        description="Create what a daily authenticated scan of one host needs.",
        epilog="Options go after <name> and <host>.",
        allow_abbrev=False,
    )
    add = parser.add_argument
    add("name", type=_name, help="the host's name in the inventory")
    add("host", type=_single_host, help="the one IP address or host name to scan")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="look up only, create nothing"
    )
    mode.add_argument(
        "--credential-only", action="store_true", help="prepare only the credential"
    )
    mode.add_argument(
        "--require-key-sha256", metavar="HEX", help="require the installed public key"
    )
    add("--prefix", type=_name, default="lsc", help="first part of every object name")
    add("--login", type=_name, default="gvmscan", help="the scan account on the host")
    add("--ssh-port", type=_port, default=22, help="the port of the host's sshd")
    add(
        "--daily-at",
        type=_clock,
        default=time(20, 0),
        help="time of the daily scan, HH:MM",
    )
    add(
        "--timezone",
        type=_zone,
        default="UTC",
        help="time zone of --daily-at, Area/City",
    )
    add(
        "--observer",
        action="append",
        default=[],
        metavar="USER",
        help="can read the task",
    )
    add("--scan-config", default="Full and fast")
    add("--port-list", default="All IANA assigned TCP")
    add("--scanner", default="OpenVAS Default")
    add(
        "--alive-test",
        default=AliveTest.CONSIDER_ALIVE.value,
        choices=[test.value for test in AliveTest],
    )
    return parser.parse_args(arguments)


def daily_icalendar(uid: str, at: time, zone: str, day: date) -> str:
    """A daily recurrence, shaped like the web interface's: DTSTART in UTC, the zone apart."""
    start = (
        f"{datetime.combine(day, at, ZoneInfo(zone)).astimezone(UTC):%Y%m%dT%H%M%SZ}"
    )
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//gb-lsc-onboarding//onboard-ssh-host//EN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{start}",
        f"DTSTART:{start}",
        "RRULE:FREQ=DAILY",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def _find(listing: Callable[..., Element], kind: str, name: str) -> Element | None:
    """The object of that exact name, with the get_* command given."""
    # rows=-1: without it, gvmd returns one page, and the object could be on another.
    answer = listing(filter_string=f'name="{name}" rows=-1')
    found = [
        element for element in answer.findall(kind) if element.findtext("name") == name
    ]
    if len(found) > 1:
        raise OnboardError(
            f"{len(found)} {kind} objects are named {name!r}: keep one, then rerun"
        )
    return found[0] if found else None


def _feed_object(
    listing: Callable[..., Element], kind: str, name: str, option: str
) -> str:
    element = _find(listing, kind, name)
    if element is None:
        raise OnboardError(
            f"{kind} {name!r} not found: wait for the feed sync to end (web interface, "
            f"Administration, Feed Status), or name another one with {option}"
        )
    return element.get("id")


def _linked_id(element: Element, kind: str) -> str | None:
    """The id of an object another one refers to. gvmd writes id="" for none."""
    linked = element.find(kind)
    return linked.get("id") or None if linked is not None else None


def _public_key(gmp: Gmp, credential_id: str, name: str) -> str:
    answer = gmp.get_credential(credential_id, credential_format="key")
    key = " ".join((answer.findtext("credential/public_key") or "").split())
    if not key:
        raise OnboardError(
            f"credential {name} has no public key to read, so gvmd did not generate it: "
            "review it or choose another prefix"
        )
    return key


def _check_conflicts(
    wanted: Namespace,
    names: dict[str, str],
    credential: Element | None,
    target: Element | None,
    schedule: Element | None,
    task: Element | None,
) -> None:
    """Stop on an object that has the expected name but would not scan this host as asked."""
    if credential is not None and credential.findtext("login") != wanted.login:
        raise OnboardError(
            f"credential {names['credential']} exists with another login than {wanted.login}: "
            "review it or choose another prefix"
        )
    if target is not None:
        if (target.findtext("hosts") or "").strip().lower() != wanted.host:
            raise OnboardError(
                f"target {names['target']} exists for another host than {wanted.host}: "
                "verify the target or choose another name"
            )
        credential_id = credential.get("id") if credential is not None else None
        if (
            credential_id is None
            or _linked_id(target, "ssh_credential") != credential_id
        ):
            # The host would get a key the scanner does not use.
            raise OnboardError(
                f"target {names['target']} exists with another SSH credential than "
                f"{names['credential']}: review it or choose another prefix"
            )
        port = target.findtext("ssh_credential/port")
        if port and port != str(wanted.ssh_port):
            raise OnboardError(
                f"target {names['target']} logs in on port {port}, not {wanted.ssh_port}: "
                f"pass --ssh-port {port}, or review it or choose another prefix"
            )
    if task is not None:
        target_id = target.get("id") if target is not None else None
        if target_id is None or _linked_id(task, "target") != target_id:
            raise OnboardError(
                f"task {names['task']} exists on another target than {names['target']}: "
                "review it or choose another prefix"
            )
        if (
            schedule is not None
            and _linked_id(task, "schedule") == schedule.get("id")
            and schedule.findtext("timezone") != wanted.timezone
        ):
            print(
                f"note: schedule {names['schedule']} stays in time zone "
                f"{schedule.findtext('timezone')}, requested {wanted.timezone}",
                file=sys.stderr,
            )
    elif schedule is not None and schedule.findtext("timezone") != wanted.timezone:
        raise OnboardError(
            f"schedule {names['schedule']} exists in time zone {schedule.findtext('timezone')}, "
            f"not {wanted.timezone}: pass --timezone {schedule.findtext('timezone')}, or another "
            "--daily-at, then rerun"
        )


def onboard(gmp: Gmp, wanted: Namespace) -> str | None:
    """Create what is missing for one host. Returns its public key, None before there is one."""
    names = {
        "credential": f"{wanted.prefix}-{wanted.name}-ssh",
        "target": f"{wanted.prefix}-{wanted.name}",
        "schedule": f"{wanted.prefix}-daily-{wanted.daily_at:%H%M}",
        "task": f"{wanted.prefix}-{wanted.name} authenticated",
    }

    def ensure(
        kind: str, existing: Element | None, create: Callable[[], Element]
    ) -> str | None:
        if existing is not None:
            object_id, action = existing.get("id"), "exists"
        elif wanted.dry_run:
            object_id, action = None, "would create"
        else:
            object_id, action = create().get("id"), "created"
        print(f"{kind} {names[kind]}: {action}", file=sys.stderr)
        return object_id

    config_id = _feed_object(
        gmp.get_scan_configs, "config", wanted.scan_config, "--scan-config"
    )
    port_list_id = _feed_object(
        gmp.get_port_lists, "port_list", wanted.port_list, "--port-list"
    )
    scanner_id = _feed_object(gmp.get_scanners, "scanner", wanted.scanner, "--scanner")

    # Look everything up and refuse conflicts first: a refused host leaves nothing behind.
    credential = _find(gmp.get_credentials, "credential", names["credential"])
    target = _find(gmp.get_targets, "target", names["target"])
    schedule = _find(gmp.get_schedules, "schedule", names["schedule"])
    task = _find(gmp.get_tasks, "task", names["task"])
    _check_conflicts(wanted, names, credential, target, schedule, task)
    # The operator may have edited the task in the web interface. Show drift
    # without changing any existing scan policy.
    for obj, kind, expected, label in (
        (target, "port_list", port_list_id, "port list"),
        (task, "scanner", scanner_id, "scanner"),
        (task, "config", config_id, "scan config"),
    ):
        if obj is not None and _linked_id(obj, kind) != expected:
            print(
                f"note: {obj.findtext('name')} keeps its existing {label}, "
                "which differs from the request",
                file=sys.stderr,
            )
    public_key = None
    if credential is not None:
        public_key = _public_key(gmp, credential.get("id"), names["credential"])

    if wanted.require_key_sha256 is not None and (
        not public_key
        or hashlib.sha256(public_key.encode()).hexdigest() != wanted.require_key_sha256
    ):
        raise OnboardError(
            "the prepared credential is missing or its public key changed, rerun"
        )

    # No key and no password in the command: gvmd generates the key pair.
    credential_id = ensure(
        "credential",
        credential,
        lambda: gmp.create_credential(
            names["credential"], "usk", login=wanted.login, comment=COMMENT
        ),
    )
    if public_key is None and credential_id is not None:
        public_key = _public_key(gmp, credential_id, names["credential"])

    if wanted.credential_only:
        return public_key

    target_id = ensure(
        "target",
        target,
        lambda: gmp.create_target(
            names["target"],
            hosts=[wanted.host],
            port_list_id=port_list_id,
            ssh_credential_id=credential_id,
            ssh_credential_port=wanted.ssh_port,
            alive_test=wanted.alive_test,
            comment=COMMENT,
        ),
    )

    if task is not None and (
        schedule is None or _linked_id(task, "schedule") != schedule.get("id")
    ):
        # Rescheduled by hand. Creating the schedule would leave it unused.
        print(
            f"note: task {names['task']} is not on schedule {names['schedule']} and is left as "
            "it is: change its schedule in the web interface",
            file=sys.stderr,
        )
        schedule_id = None
    else:
        today = datetime.now(ZoneInfo(wanted.timezone)).date()
        schedule_id = ensure(
            "schedule",
            schedule,
            lambda: gmp.create_schedule(
                names["schedule"],
                daily_icalendar(
                    names["schedule"], wanted.daily_at, wanted.timezone, today
                ),
                wanted.timezone,
                comment=COMMENT,
            ),
        )

    ensure(
        "task",
        task,
        lambda: gmp.create_task(
            names["task"],
            config_id,
            target_id,
            scanner_id,
            schedule_id=schedule_id,
            observers=wanted.observer,
            comment=COMMENT,
        ),
    )
    return public_key


def main(gmp: Gmp, args: Namespace) -> None:
    # gvm-script keeps the options it does not know, all of ours, apart from the other arguments.
    wanted = parse_arguments([*args.script[1:], *args.script_args])
    try:
        if args.username and args.username.lower() == "admin":
            raise OnboardError("use a dedicated GMP account with the User role")
        public_key = onboard(gmp, wanted)
    except (OnboardError, GvmError, OSError) as error:
        # Caught here because gvm-script prints tracebacks to stdout, the public key's place.
        print(f"onboard-ssh-host: {wanted.name}: {error}", file=sys.stderr)
        if not args.username:
            print(
                "onboard-ssh-host: no GMP user: set username and password in the [gmp] section "
                "of the gvm-tools configuration file",
                file=sys.stderr,
            )
        sys.exit(1)
    if public_key:
        print(public_key)


if __name__ == "__gmp__":
    main(gmp, args)
