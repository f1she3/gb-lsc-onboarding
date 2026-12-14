# gb-lsc-onboarding

Onboard Linux hosts for authenticated scans (local security checks over SSH) in Greenbone Community Edition, in one run, without a private key ever leaving gvmd.

> **Status: pre-alpha.** The design is settled in [docs/design.md](docs/design.md); the code is being ported from a working lab setup.
> Not affiliated with or endorsed by Greenbone AG. "Greenbone" and "OpenVAS" are trademarks of Greenbone AG.

## The problem

An authenticated scan needs, for every host, a credential in gvmd, a target that uses it, a task and a schedule, and on the host an account that accepts the credential's key. Done by hand, one host at a time, each step is a chance to weaken the host the scan is meant to assess: a reused personal key, an account with sudo, a password login, a key file the scan account can rewrite.

## What it does

One run per inventory, two sides per host:

- **Greenbone side**: a [gvm-tools](https://github.com/greenbone/gvm-tools) script, `scripts/onboard-ssh-host.gmp.py`, run with `gvm-script` over any GMP connection (unix socket, TLS or SSH). Under a dedicated gvmd account with the `User` role, it creates a credential whose key pair gvmd generates, a target, a schedule and a task, then prints the public key, and only that.
- **Host side**: an Ansible role, `roles/scan_account`, for Debian, Ubuntu and RHEL-family hosts. It creates an unprivileged scan account that accepts that one key, only from the scanner's addresses, from a key file only root can change, with password logins and every kind of forwarding disabled for that account. It validates the sshd configuration before applying it and checks sshd's effective settings afterwards.

The example playbook, `playbooks/onboard.yml`, wires both sides together.

## Access to your hosts

Ansible logs in to each host with your own account, which needs sudo. The playbook checks this before anything else: a host it cannot log in to, or become root on, gets a message naming the fix, and nothing is created in Greenbone for it. A host key that changed since your last login stops that host: verify the new fingerprint through a channel you trust before you accept it.

| How you log in to your hosts today | Run |
|---|---|
| SSH key, sudo without a password | `uv run ansible-playbook -i inventory.ini playbooks/onboard.yml` |
| SSH key, sudo asks for a password | the same, with `-K` |
| A password: switch to a key, once | `ssh-copy-id <user>@<host>` for each host, then as above |
| A password, kept | the same, with `-k`, and `-K` if sudo asks for a password |

- Ansible asks for these passwords once, before it contacts any host, and uses them for every host of the run. Left empty, the sudo password is the SSH password. For hosts with different passwords, run one host at a time with `--limit <host>`.
- The tool keeps no password, and `-k` needs no `sshpass` with ansible-core 2.19 or later, the minimum here.
- However you log in, the scan account accepts its key only: your login installs it, nothing more.
- The Greenbone side never asks for a password: the GMP account's is in a gvm-tools configuration file only you can read.

## Security model

In short: the private key exists only in gvmd; the scan account has no password, no sudo and no way to add keys or tunnels; `from=` is required unless explicitly waived. Details, residual risks and the settings that weaken it: [docs/threat-model.md](docs/threat-model.md).

## Scope

- In: Linux hosts over SSH, Greenbone Community Edition (tested so far with gvmd 26 and GMP 22.7, ansible-core 2.21).
- Out, for now: Windows (SMB, WinRM), network devices and hypervisors, privilege escalation, agent-based scanning.

## Development

```sh
uv sync                    # tools for tests and lint
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run ansible-lint
uv run pre-commit install  # commit message and secret checks
```

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

GPL-3.0-or-later, see [LICENSE](LICENSE), as gvm-tools and python-gvm.
