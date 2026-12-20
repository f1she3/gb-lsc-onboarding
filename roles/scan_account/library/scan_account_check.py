"""Read-only checks on the managed host, including the complete proposed sshd config."""

import grp
import os
import pwd
import re
import stat
import tempfile
from ipaddress import ip_address
from pathlib import Path

from ansible.module_utils.basic import AnsibleModule


class UnmanagedAccount(ValueError):
    """An existing account has no ownership record at preflight."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def trusted(path, directory=False):
    """Refuse symlinks, writable paths and files the role cannot safely manage."""
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(
        kind(info.st_mode)
        and info.st_uid == 0
        and not info.st_mode & 0o022
        and (directory or info.st_nlink == 1),
        f"Unsafe owner, type or permissions on {path}",
    )


def identity(module, user, keys, dropin, phase):
    marker = keys / f".{user}.owner"
    key = keys / user
    home = Path("/home") / user
    try:
        account = pwd.getpwnam(user)
    except KeyError:
        require(phase in ("preflight", "pre_install"), "The scan account is missing")
        for path in (marker, key, dropin, home):
            require(not os.path.lexists(path), f"Refusing to adopt existing path {path}")
        try:
            grp.getgrnam(user)
        except KeyError:
            return False
        raise ValueError("A group already uses the requested scan account name") from None

    uid, gid = account.pw_uid, account.pw_gid
    require(
        uid != 0 and gid != 0 and account.pw_dir == str(home) and grp.getgrgid(gid).gr_name == user,
        "Refusing a privileged or incompatible account",
    )
    if phase != "created":
        try:
            trusted(marker)
        except FileNotFoundError as error:
            if phase == "preflight":
                raise UnmanagedAccount from None
            raise ValueError("Unmanaged account. Review account ownership.") from error
        require(
            marker.read_text().strip() == f"{user}:{uid}:{gid}", "Scan account identity changed"
        )
    for path in (key, dropin):
        if os.path.lexists(path):
            trusted(path)
    require(set(os.getgrouplist(user, gid)) == {gid}, "Scan account has supplementary groups")
    sudo = module.get_bin_path("sudo", required=True)
    rc, out, err = module.run_command(
        [sudo, "-n", "-l", "-U", user], environ_update={"LC_ALL": "C"}
    )
    # A missing sudoers policy, plugin error or failed lookup must not count as a denial.
    denied = f"User {user} is not allowed to run sudo on "
    require(
        rc in (0, 1) and re.fullmatch(re.escape(denied) + r"\S+\.", (out + err).strip()),
        "Scan account has sudo privileges or sudo policy could not be verified",
    )
    return True


def effective(module, config, addresses):
    p = module.params
    expected = {
        "authorizedkeysfile": p["keys"] + "/%u",
        "authenticationmethods": "publickey",
        "pubkeyauthentication": "yes",
        "authorizedkeyscommand": "none",
        "trustedusercakeys": "none",
        "passwordauthentication": "no",
        "kbdinteractiveauthentication": "no",
        "allowtcpforwarding": "no",
        "allowagentforwarding": "no",
        "allowstreamlocalforwarding": "no",
        "x11forwarding": "no",
        "permittunnel": "no",
    }
    for source in addresses:
        condition = f"user={p['user']},host=scanner,addr={source}"
        rc, output, error = module.run_command(
            [p["sshd"], "-T", "-f", str(config), "-C", condition]
        )
        require(rc == 0, f"sshd rejected the complete configuration for {source}: {error}")
        lines = set(output.splitlines())
        for name, value in expected.items():
            require(f"{name} {value}" in lines, f"Check effective sshd {name} for {source}")


def check(module):
    p = module.params
    user = p["user"]
    require(
        re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", user) and user != "root",
        "Choose a dedicated lowercase scan_account_user",
    )
    require(p["source"] or p["allow_any"], "Set scan_account_source to the scanner addresses")
    addresses = p["source"].split(",") if p["source"] else ["192.0.2.1"]
    for source in addresses:
        require(
            "%" not in source and not ip_address(source).is_unspecified,
            "Use individual scanner IP addresses",
        )
    keys, directory, config = (Path(p[k]) for k in ("keys", "directory", "config"))
    for path in (keys, directory, config):
        require(path.is_absolute() and ".." not in path.parts, "Use absolute SSH paths")
        for parent in path.parents:
            trusted(parent, directory=True)
    trusted(directory, directory=True)
    trusted(config)
    if os.path.lexists(keys):
        trusted(keys, directory=True)
    module.get_bin_path("sudo", required=True)
    dropin = directory / f"{user}.conf"
    exists = identity(module, user, keys, dropin, p["phase"])
    if p["phase"] == "installed":
        effective(module, config, addresses)
        return exists

    # Preserve the Include's position and lexical order. sshd must see the real
    # main config and adjacent drop-ins, including any earlier Match rules.
    pattern = re.compile(
        r"^[ \t]*Include[ \t]+" + re.escape(str(directory)) + r"/\*\.conf[ \t]*(?:#.*)?$",
        re.M | re.I,
    )
    main = config.read_text()
    require(len(pattern.findall(main)) == 1, f"Expected one Include {directory}/*.conf in {config}")
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / dropin.name
        candidate.write_text(p["rules"])
        files = sorted(
            {dropin, *(f for f in directory.glob("*.conf") if not f.name.startswith("."))}
        )
        includes = "\n".join(f'Include "{candidate if f == dropin else f}"' for f in files)
        proposed = Path(tmp) / "sshd_config"
        proposed.write_text(pattern.sub(lambda _: includes, main))
        effective(module, proposed, addresses)
    return exists


def main():
    module = AnsibleModule(
        argument_spec={
            "user": dict(required=True),
            "source": dict(required=True),
            "allow_any": dict(type="bool", required=True),
            "keys": dict(required=True),
            "directory": dict(required=True),
            "config": dict(required=True),
            "sshd": dict(required=True),
            "rules": dict(required=True),
            "phase": dict(
                choices=["preflight", "pre_install", "created", "installed"], required=True
            ),
        },
        supports_check_mode=True,
    )
    try:
        exists = check(module)
    except UnmanagedAccount:
        module.exit_json(changed=False, exists=True, unmanaged=True)
    except (OSError, KeyError, ValueError) as error:
        module.fail_json(msg=str(error))
    module.exit_json(changed=False, exists=exists, unmanaged=False)


if __name__ == "__main__":
    main()
