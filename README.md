# gb-lsc-onboarding

Set up daily authenticated Greenbone scans for Linux hosts you manage. Ansible creates a dedicated SSH account on each host and schedules the scan in Greenbone Community Edition. The private key stays in Greenbone's manager (`gvmd`).

> **Pre-alpha.** Start with one host. The playbook changes its SSH configuration and reloads `sshd` when needed.

## Quick start

You need a running [Greenbone Community Containers](https://greenbone.github.io/docs/latest/22.4/container/workflows.html#using-gvm-tools-for-cli-access) installation with synced feeds, [uv](https://docs.astral.sh/uv/) and SSH access with sudo to a Linux host. Run these commands from the repository root as a non-root user who can access the running Compose project.

### 1. Create your local files

```sh
uv sync --locked
cp -n examples/inventory.example.ini inventory.ini
(umask 077 && cp -n examples/gvm-tools.conf.example gvm-tools.conf.local)
```

Git ignores both copies. The commands leave existing files intact.

### 2. Connect Greenbone and one host

In Greenbone, open **Administration → Users** and create a dedicated account with the **User** role. Never use an administrator account.

Edit the two local files. Keep `web-01` as the host name for this walkthrough.

| File | What to set |
|---|---|
| `gvm-tools.conf.local` | Enter the Greenbone username and password. Keep this file private (mode `0600`). |
| `inventory.ini` | Replace `ansible_host` and `ansible_user` with the host address and your existing SSH login. |
| `inventory.ini` | Set `scan_account_source` to **the scanner IP the host sees**. This can differ from the Ansible machine's IP. |
| `inventory.ini` | Uncomment `lsc_onboarding_compose_file` and enter the full path to your running project's Compose file. [Using a local socket instead?](docs/operations.md#connecting-to-greenbone) |

The example schedules scans at **20:00 Europe/Berlin**. Review [`lsc_onboarding_gvm_options`](docs/operations.md#inventory-options) before applying.

#### Access to your hosts

Verify the host's SSH fingerprint first. Add `-K` if sudo prompts for a password, `-k` for an SSH password, or both. Use the same flags for preview and apply. Keep passwords out of inventory and command lines. [More about SSH access](docs/operations.md#ssh-and-sudo)

### 3. Preview and apply

The playbook creates a separate, unprivileged account named `gvmscan`. If that name is already in use, [choose a fresh name](docs/operations.md#account-conflicts).

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01 --check --diff
```

Look for `would create` or `exists` beside each Greenbone object. A preview can show `changed=0` even when it lists planned changes. If the host and schedule look right, apply them.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --limit web-01
```

### 4. Confirm authentication

Find **lsc-web-01 authenticated** in Greenbone. After the first scheduled scan, open its report and check **Hosts → Auth** for SSH success. A successful playbook run alone can't confirm the scanner logged in.

[Add more hosts](docs/operations.md#add-more-hosts) · [Troubleshoot a failed scan](docs/operations.md#ssh-authentication-failed) · [Recover or remove a host](docs/operations.md#recovery-and-removal)

## Project reference

[Operator guide](docs/operations.md) · [Security model](docs/threat-model.md) · [Design decisions](docs/design.md) · [Contributing](CONTRIBUTING.md) · [Report a vulnerability](SECURITY.md) · [GPL-3.0-or-later](LICENSE)

This project is independent of Greenbone AG. Greenbone and OpenVAS are trademarks of Greenbone AG.
