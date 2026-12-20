# gb-lsc-onboarding

Use [`playbooks/onboard.yml`](playbooks/onboard.yml) to set up daily authenticated Greenbone scans for a Linux inventory. Ansible creates the scan objects in Greenbone and installs the matching SSH public key on each host. The private key stays in gvmd.

> **Pre-alpha.** Try one host first. This project is independent of Greenbone AG. "Greenbone" and "OpenVAS" are trademarks of Greenbone AG.

## Quick start

This example uses a controller that can reach gvmd through its Unix socket. Run the commands from the repository root as a non-root user with socket access. A socket inside Docker Desktop is only available to containers sharing its volume.

You need [uv](https://docs.astral.sh/uv/), a Greenbone Community Edition instance with its feeds loaded, and SSH access with sudo to a Linux host you manage. In Greenbone, create a dedicated GMP user with the `User` role. Keep the administrator account separate.

### 1. Set up the controller

```sh
uv sync --locked
cp -n examples/inventory.example.ini inventory.ini
(umask 077 && touch gvm-tools.conf.local)
chmod 600 gvm-tools.conf.local
```

Edit `gvm-tools.conf.local` with the dedicated user's credentials and the controller's socket path. Keep passwords out of the inventory and command line. Both local files are ignored by Git.

```ini
[gmp]
username = onboarder
password = <replace with the dedicated user's password>

[unixsocket]
socketpath = /run/gvmd/gvmd.sock
```

### 2. Choose one host

Edit [the example inventory](examples/inventory.example.ini) in your local `inventory.ini` copy. Replace the documentation addresses and remove any unused hosts.

- Keep `web-01` as the inventory name for the commands below, or substitute your own stable name. Greenbone uses it to find existing objects on reruns.
- Set `ansible_host` and `ansible_user` to the host address and your existing SSH login. Verify the host key before running Ansible. Add `-K` to the playbook commands if sudo prompts for a password, and `-k` if you log in with a password: see [Access to your hosts](#access-to-your-hosts).
- Set `scan_account_source` to the scanner's address **as the host sees it**. Check the host's SSH log if the scanner uses NAT or a VPN. The Ansible controller may have a different address.
- Review `lsc_onboarding_gvm_options`. The example schedules scans at 20:00 Europe/Berlin. Keep these options separate from the command in `lsc_onboarding_gvm_script`.

### 3. Preview, apply and verify

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01 --check --diff
```

Check mode contacts gvmd without creating objects. On a new host there is no public key yet, so Ansible skips the account setup. Review the inventory before applying. The role manages the dedicated `gvmscan` account, replaces its authorized key and reloads sshd when its configuration changes.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01
```

In Greenbone, find the task `lsc-web-01 authenticated` and check its schedule. After the first scan, open the report's **Hosts** tab and confirm SSH authentication in the **Auth** column. A successful playbook run alone cannot confirm that the scanner can log in.

Once verified, run the same playbook for all hosts in `scan_targets`.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml
```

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

## How it works

The playbook runs [the gvm-tools script](scripts/onboard-ssh-host.gmp.py) on the controller to create a credential, target, schedule and task. It reuses existing objects and stops on conflicting credentials or targets. Changing the inventory time does not move an existing task to a new schedule.

The [scan_account role](roles/scan_account) sets up an unprivileged account with a root-owned key file. It restricts SSH to the scanner's addresses, disables password login and forwarding for this account, and checks the effective sshd settings. See the [threat model](docs/threat-model.md) for exceptions and the [design notes](docs/design.md) for defaults and limitations.

The role targets Debian, Ubuntu and RHEL-family hosts. Windows, network appliances, hypervisors and agent-based scans are outside its scope.

## Development

```sh
uv sync
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run ansible-lint
uv run pre-commit install
```

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). See [SECURITY.md](SECURITY.md) for security reports.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE), as gvm-tools and python-gvm.
