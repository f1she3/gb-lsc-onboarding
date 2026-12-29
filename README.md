# Authenticated Linux scans with Greenbone Community Edition

[![CI](https://github.com/f1she3/gb-lsc-onboarding/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/f1she3/gb-lsc-onboarding/actions/workflows/ci.yml)
[![License GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-315780)](LICENSE)
[![Linux tests on four distributions](https://img.shields.io/badge/Linux-4%20tested%20images-18775C)](#tested-platforms)

**Set up a Linux host for daily authenticated scans from one Ansible inventory.** Greenbone can then log in over SSH to check installed packages against security advisories.

Normally you have to coordinate a Linux account, its SSH key and four Greenbone objects for each host. `gb-lsc-onboarding` handles both sides. The manager keeps the private key. Ansible installs the public key for a restricted account. Reruns reuse matching objects and flag conflicts.

[Quick start](#quick-start) · [How it works](#how-it-works) · [Tested platforms](#tested-platforms) · [Operator guide](docs/operations.md)

> **Pre-alpha.** Bring an existing Greenbone Community Edition installation. Start with one host. [Live verification](docs/acceptance.md#live-verification) passed on one installation. A second independent installation is still pending.

## Quick start

| Command | What it does |
|---|---|
| `./onboard init` | Asks for your settings and creates two local files. |
| `./onboard preview web-01` | Checks access and shows what would change on the host and in Greenbone. |
| `./onboard apply web-01` | Configures SSH and schedules a daily scan. |

![A preview proposes four objects for web-01. The first apply creates the task. A second apply reuses it with zero changes.](docs/demo.svg)

*Selected output from a fictitious example with a simulated manager.* [Reproduce the isolated demo](docs/acceptance.md#what-ci-verifies) without a live Greenbone installation.

### 1. Prepare your accounts

Run these commands from the repository root as a **non-root user** on the machine that runs Ansible. Install [uv](https://docs.astral.sh/uv/) first. The wrapper installs the project's locked dependencies on first use.

You need a running [Greenbone Community Containers](https://greenbone.github.io/docs/latest/22.4/container/workflows.html#using-gvm-tools-for-cli-access) project with synced feeds and access to its Compose file, or [direct access to the manager socket](docs/operations.md#connecting-to-greenbone).

| Account | What to do |
|---|---|
| Greenbone user | In **Administration → Users**, create a dedicated account with the **User** role. Never use an administrator account. |
| Your Linux login | Log in to the host over SSH, verify its fingerprint through a trusted channel and confirm you can use sudo. |
| Scan account | Leave `gvmscan` available. Ansible creates this unprivileged account during apply. [Already in use?](docs/operations.md#account-conflicts) |

### 2. Create your local configuration

**Already have `inventory.ini` and `gvm-tools.conf.local`?** [Skip to preview](#3-preview-and-apply). If only one exists, [complete the missing file](docs/operations.md#manual-configuration). The setup command never overwrites either file.

```sh
./onboard init
```

Use your own values in place of these examples. Press Enter to accept a default in brackets.

| Prompt | Example | What it means |
|---|---|---|
| Inventory name | `web-01` | Stable name for this host. Use it in the next two commands. |
| Host address | `192.0.2.10` | IP address or DNS name of the Linux host. |
| SSH login and port | `ops`, then `22` | Your existing Linux login and SSH port. |
| Scanner IP | `198.51.100.5` | Source IP the host sees when the scanner connects. Check the host's SSH logs if NAT or a VPN changes it. |
| Compose file | `/path/to/compose.yaml` | Path to the running project's Compose file. For a direct manager socket, type `local` and enter the socket path. |
| Greenbone credentials | `onboarder`, then its password | The dedicated Greenbone user. Password input is hidden. |

`init` creates two Git-ignored files that only your user can read and write (mode `0600`).

- `inventory.ini` contains the host settings and schedule. Review the default **20:00 Europe/Berlin** and [adjust it before applying](docs/operations.md#inventory-options) if needed.
- `gvm-tools.conf.local` contains the Greenbone username and password in plaintext. Keep this file private.

### 3. Preview and apply

#### Access to your hosts

Use your inventory name in place of `web-01`. If sudo prompts for a password, append `-K` to **both** commands. Use `-k` for an SSH password or `-k -K` for both. Ansible prompts for them.

```sh
./onboard preview web-01
```

**See `WARNING - Skipping web-01`?** The scan account already exists and Ansible has no record of creating it. Preview and apply both skip this host and leave its account and Greenbone setup untouched. [Review the account or choose an unused name](docs/operations.md#account-conflicts) before retrying.

Check the host address, SSH port, scan account and allowed scanner IP. On a first run, look for lines like these even if Ansible reports `changed=0`.

```text
target lsc-web-01: would create
schedule lsc-daily-2000: would create
```

On reruns, `exists` means Greenbone will reuse that object. Review any conflicts or schedule differences before continuing.

If the settings look right, apply them to this host.

```sh
./onboard apply web-01
```

Ansible configures the account, restricts its SSH key to the scanner, and reloads `sshd` if needed. It verifies the public key before creating a new scheduled task.

### 4. Confirm authentication

In Greenbone, look for the task named `lsc-<inventory name> authenticated`, for example **lsc-web-01 authenticated**. Check its next scheduled run. After the first scan, open the report and confirm SSH success under **Hosts → Auth**. A successful playbook run alone can't confirm the scanner logged in.

[Add more hosts](docs/operations.md#add-more-hosts) · [Troubleshoot authentication](docs/operations.md#ssh-authentication-failed) · [Recover or remove a host](docs/operations.md#recovery-and-removal)

## How it works

```mermaid
sequenceDiagram
    participant H as Linux host
    participant A as Ansible controller
    participant M as Greenbone manager
    participant S as Scanner
    A->>H: Check access and SSH policy
    A->>M: Prepare the SSH credential
    M-->>A: Return the public key
    A->>H: Install the key and restrict access
    A->>M: Confirm key and schedule the task
    M->>S: Start the scheduled task
    S->>H: Connect over SSH as gvmscan
```

- **Account ownership.** A root-owned record ties the account to its user and group IDs. An unmanaged account triggers a warning and a skip before the first manager request.
- **Restricted access.** The scan account has no sudo access or usable password. The installed policy restricts key use to the configured scanner addresses and disables forwarding.
- **Recovery.** The playbook checks that the manager still returns the installed public key before creating a scheduled task. An interrupted apply can leave a credential or account behind. [Review recovery steps](docs/operations.md#recovery-and-removal) before retrying.

## Tested platforms

| Disposable Linux host | Role and rerun checks | Real SSH sessions | Guided workflow with simulated manager |
|---|---|---|---|
| Debian 12 | Pass | Pass | Pass |
| Debian 13 | Pass | Pass | — |
| Ubuntu 24.04 | Pass | Pass | — |
| Rocky Linux 9 | Pass | Pass | — |

The [CI workflow](.github/workflows/ci.yml) tests key login, source restrictions, password refusal, key file permissions and forwarding denial in network-isolated containers. A dash means that job runs only on Debian 12. The [acceptance checklist](docs/acceptance.md) tracks live manager verification separately.

## Project reference

[Operator guide](docs/operations.md) · [Security model](docs/threat-model.md) · [Design decisions](docs/design.md) · [Contributing](CONTRIBUTING.md) · [Report a vulnerability](SECURITY.md) · [GPL-3.0-or-later](LICENSE)

This project is independent of Greenbone AG. Greenbone and OpenVAS are trademarks of Greenbone AG.
