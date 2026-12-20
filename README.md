# gb-lsc-onboarding

Use [`playbooks/onboard.yml`](playbooks/onboard.yml) to set up daily authenticated Greenbone scans for a Linux inventory. Ansible creates the scan objects in Greenbone and installs the matching SSH public key on each host. The private key stays in gvmd.

> **Pre-alpha.** Try one host first. This project is independent of Greenbone AG. "Greenbone" and "OpenVAS" are trademarks of Greenbone AG.

## Quick start

Start with a running [Greenbone Community Containers installation](https://greenbone.github.io/docs/latest/22.4/container/workflows.html#using-gvm-tools-for-cli-access) and synchronized feeds. Use the same Compose project and Docker context as the running manager. The playbook starts a disposable `gvm-tools` container on its existing socket volume. Ansible stays on the controller. A direct Unix socket also works.

You need [uv](https://docs.astral.sh/uv/), a non-root controller user and administrative SSH access with sudo to a Linux host you manage. In Greenbone, open **Administration → Users**, create a dedicated account with the **User** role and save its password securely. Verify the assigned role in Greenbone. The playbook rejects the name `admin` but cannot infer privileges from a username.

### 1. Set up the controller

```sh
uv sync --locked
cp -n examples/inventory.example.ini inventory.ini
(umask 077 && touch gvm-tools.conf.local)
chmod 600 gvm-tools.conf.local
```

Edit `gvm-tools.conf.local` with the dedicated user's credentials. The file must be a regular file owned by the controller user with mode `0600`. Keep passwords out of inventory and command lines. Both local files are ignored by Git. Double any literal percent sign in a password for the gvm-tools INI parser.

```ini
[gmp]
username = onboarder
password = <replace with the dedicated user's password>

[unixsocket]
socketpath = /run/gvmd/gvmd.sock
```

For Compose, uncomment the following setting under `[scan_targets:vars]` in `inventory.ini` and replace the example path with your installation's actual Compose file.

```ini
lsc_onboarding_compose_file=/path/to/compose.yaml
```

The controller mounts just the config and script read-only into the official service. It uses your numeric UID and the [image's gvm group](https://github.com/greenbone/gvm-tools/blob/main/.docker/Dockerfile) (GID 1001). If the socket is inaccessible, verify the project, group ownership, Docker file sharing and UID mapping. Keep socket and config permissions restricted. For a controller with local socket access, leave this setting commented and set `socketpath` to the local path instead.

### 2. Choose one host

Edit [the example inventory](examples/inventory.example.ini) in your local `inventory.ini` copy. Replace the documentation addresses and remove any unused hosts.

- Keep `web-01` as the inventory name for the commands below, or substitute your own stable name. Greenbone uses it to find existing objects on reruns.
- Set `ansible_host` and `ansible_user` to the host address and your existing SSH login. Verify the host key before running Ansible. Add `-K` to the playbook commands if sudo prompts for a password, and `-k` if you log in with a password: see [Access to your hosts](#access-to-your-hosts).
- Set `scan_account_source` to the scanner's address **as the host sees it**. Check the host's SSH log if the scanner uses NAT or a VPN. The Ansible controller may have a different address.
- Choose a fresh account name. The default is `gvmscan`. The role refuses to adopt existing users, groups, homes, keys or drop-ins. This includes accounts from earlier versions without the role's ownership record. Use a fresh name and a distinct inventory name or prefix for a separate credential.
- Review `lsc_onboarding_gvm_options`. The example uses 20:00 Europe/Berlin. Supported options are `--prefix`, `--daily-at`, `--timezone`, `--observer`, `--scan-config`, `--port-list`, `--scanner` and `--alive-test`. Set `scan_account_user` and `ansible_port` in inventory. The playbook owns the login, port and execution mode.
- Keep the example `lsc_onboarding_gvm_script` structure. Only the config path and connection type (`socket`, `tls` or `ssh`) may vary. Compose requires `socket`. Put connection settings in the config file.

### 3. Preview, apply and verify

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01 --check --diff
```

Check mode validates host prerequisites, previews the complete SSH policy for each scanner IP and lists the objects that exist or would be created. With a new credential there is no key to install yet. Review these messages even when Ansible reports zero changes. The final group and sudo checks for a new account require the apply step.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01
```

In Greenbone, find the task `lsc-web-01 authenticated` and check its schedule. After the first scan, open the report's **Hosts** tab and confirm SSH authentication in the **Auth** column. A successful playbook run alone cannot confirm that the scanner can log in.

If authentication fails, check the host detail for `Auth-SSH-Success` and the report's log results for SSH login failures. Compare the scanner address in the host's SSH logs with `scan_account_source`. Check for a ban or an incompatible SSH policy with the host administrator. Keep existing host protections in place.

Once verified, preview the rest of `scan_targets`. Hosts scheduled at the same time share a schedule. Use small inventory groups with different times if simultaneous starts would exceed capacity. Run the following command to apply the reviewed inventory.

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

After access and host preflight, the controller runs [the GMP script](scripts/onboard-ssh-host.gmp.py) to check conflicts and prepare the credential. The role verifies the account and SSH policy, reloads sshd when necessary and installs the public key. The controller checks that the credential still has the same key before creating a target, schedule and task. Reruns reuse existing objects. The playbook reports differences in scanner, port list, scan configuration, schedule assignment and timezone for manual review.

For `web-01` the default names are `lsc-web-01-ssh`, `lsc-web-01`, `lsc-daily-2000` and `lsc-web-01 authenticated`. The standalone script still performs all four steps in one call by default. See the [standalone example](docs/upstream.md).

The [scan_account role](roles/scan_account) sets up an unprivileged account with a root-owned key file. It restricts SSH to the scanner's addresses, disables password login and forwarding for this account, and checks the effective sshd settings. See the [threat model](docs/threat-model.md) for exceptions and the [design notes](docs/design.md) for defaults and limitations.

The role targets Debian, Ubuntu and RHEL-family hosts. Windows, network appliances, hypervisors and agent-based scans are outside its scope.

## Recovery and removal

- A preflight refusal creates no Greenbone objects for that host. Resolve the named conflict before retrying. An unknown account, an unexpected group or an unverifiable sudo policy requires administrator review.
- A later failure can leave a credential, a partially configured host or some other objects behind. A failed host setup cannot create a new scheduled task. Existing schedules continue to run. Check the reported stage, confirm the account and key ownership and rerun the same inventory entry. Never fabricate an ownership record to make a retry pass.
- To retire a host, disable its task schedule in Greenbone and preserve any reports you need. Confirm the identity in the root-owned `/etc/ssh/authorized_keys/.gvmscan.owner` file before removing its public key. Review active sessions and remove the dedicated account and group according to local policy. Remove only its managed drop-in and ownership file, validate the full sshd configuration and reload the service. Adapt paths for a custom account.
- Remove the task, then its unused target and credential in Greenbone. Keep a shared schedule while any other task references it. Remove the inventory entry. Inspect references before permanently deleting anything.

## Development

```sh
uv sync
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run ansible-lint
uv run pre-commit install
```

The [isolated Linux tests](tests/integration/run.sh) run on four distributions in CI. They exercise local account management and OpenSSH configuration with a fictive public key. They do not authenticate to a live scanner. See the [release checklist](docs/upstream.md) for the remaining integration checks.

Contributions follow [CONTRIBUTING.md](CONTRIBUTING.md). See [SECURITY.md](SECURITY.md) for security reports.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE), as gvm-tools and python-gvm.
