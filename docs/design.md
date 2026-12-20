# Design

For setup, use the [quick start](../README.md#quick-start). For settings, reruns and recovery, see the [operator guide](operations.md).

This log preserves earlier decisions. Start with **D9–D12** for the current controller, account and scheduling checks. New decisions supersede older ones without rewriting them.

## Problem

Greenbone runs local security checks when it can log in to a host over SSH: it reads the installed packages and compares them with the advisories in its feed. Setting this up takes, per host, a credential in gvmd, a target, a task and a schedule, and on the host an account that accepts the credential's key. Greenbone documents these steps for its web interface, one host at a time, and every manual step can weaken the host it is meant to assess.

## Scope

- In: Linux hosts reachable over SSH, from Greenbone Community Edition (gvmd reached over a unix socket, TLS or SSH).
- Out, for now: Windows (SMB, WinRM), network devices and hypervisors, privilege escalation, agent-based scanning.

## D1 - gvmd generates the key pair

The credential is created without a private key, so gvmd generates the pair and keeps the private key in its encrypted credential store. Only the public key is read back (credential format `key`) and installed on the host.

Rejected: a key generated on the controller and uploaded, which leaves a copy of the private key outside gvmd. This is what gvm-tools' `create-credentials-from-csv.gmp.py` does, from a key file.

## D2 - The Greenbone side is a gvm-tools script

`scripts/onboard-ssh-host.gmp.py` runs with `gvm-script`. Every Community Edition install already has it (the compose file ships a `gvm-tools` service), and it speaks GMP over a unix socket, TLS or SSH. The script needs no package of its own and follows gvm-tools conventions, so it can be proposed to `greenbone/gvm-tools` unchanged.

Rejected: a Python package or an Ansible module of our own, one more dependency on the controller; the `greenbone_gvm` Ansible collection, unmaintained (a single 2024 release, python-gvm pinned, `admin` in its examples).

## D3 - The host side is an Ansible role, configured by role defaults only

Role defaults have the lowest precedence in Ansible, so inventory values always apply. A play var or a role `vars/` file outranks the inventory and silently drops its value: in the lab setup this project comes from, that dropped the `from=` restriction without any error. A test forbids `roles/*/vars/`.

## D4 - The scan account

- A dedicated account with no usable password, no sudo and no extra group. The password field is `*`, which matches nothing; not `!` (`usermod -L`), which sshd treats as a locked account when `UsePAM no` and then refuses even key logins (seen on a Debian 13 cloud image). Its shell is `/bin/bash`: Greenbone's commands use sh syntax, which an administrator's fish or zsh would break.
- One key, the one gvmd generated, with `from=` set to the scanner's addresses. `from=` is required: the role fails without it, unless `scan_account_allow_any_source` is true, which the threat model documents.
- The key file belongs to root (`/etc/ssh/authorized_keys/%u`, set by `AuthorizedKeysFile` in a `Match User` drop-in). With `~/.ssh/authorized_keys`, whoever logs in with the key could rewrite the file, drop `from=` and add a key usable from anywhere. A leftover `~/.ssh/authorized_keys` is removed.
- The drop-in allows public key authentication only, and disables TCP, agent and stream-local forwarding, X11 and tunnels. It is validated with `sshd -t` before it replaces anything, and the role ends by reading sshd's effective settings with `sshd -T -C`.

## D5 - Create, never modify, by default

The script creates what is missing and reuses what exists under the expected name, so a rerun is a check. A conflicting object (another host, another login) stops it with a message saying what to delete. Changes need explicit modes, still to design (open question 3).

## D6 - Not enabled yet: `restrict` and `PermitTTY no`

They would also forbid pty allocation. The feed's package gathering requests a pty for some systems (network appliances, in what was read), and Linux hosts have not been verified without one. To enable once a scan shows that Linux checks work without a pty.

## D7 - Access is checked first, and passwords stay Ansible's

The playbook's first play logs in to every host without privileges, then runs `id -u` with the onboarding play's own `become`, and lets only uid 0 go on, before the Greenbone side runs. Inventory variables (`ansible_become`, `ansible_become_user`) outrank play keywords: the login check sets `ansible_become: false` as a task variable to stay unprivileged, and the uid check catches an inventory that turns escalation off or names another user. A host that fails gets a message naming the fix (`ssh-copy-id`, `-k`, `-K`, the become settings, the network) and leaves the run, so nothing is created in gvmd for a host the role cannot configure. An unknown host key and a changed one get different messages: a changed key means stop and verify the new fingerprint through a trusted channel. `tests/test_playbook.py` runs the playbook against local stand-ins, in normal and check mode, and checks which hosts reach the onboarding play.

The operator's passwords go through Ansible's prompts (`-k`, `-K`) and stay in memory for the run; the tool stores none. ansible-core 2.19 or later is required: its default `ssh_askpass` mechanism answers the SSH password prompt without `sshpass`. The playbook stops at once on an older version.

## D8 - The script's names, options and defaults

- **Names**: `<prefix>-<name>-ssh` (credential), `<prefix>-<name>` (target), `<prefix>-<name> authenticated` (task) and `<prefix>-daily-<HHMM>` (schedule), with `--prefix lsc` by default. `<name>` is the inventory name, unchanged: letters, digits, dots, dashes and underscores, so full domain names work. Rejected: mapping it to a slug, where two hosts could get the same names. `--prefix` also takes over objects that another tool created under the same pattern.
- **Options go after `<name> <host>`.** gvm-script parses the whole command line before the script does, and hands over the options it does not know separately (`args.script_args`). From Python 3.12 on, in `--prefix lab web-01 192.0.2.10` it takes `lab` for the first argument. So the options common to every host have their own inventory variable, `lsc_onboarding_gvm_options`, and do not go at the end of `lsc_onboarding_gvm_script`.
- **The playbook passes what both sides must agree on**: the scan account (`scan_account_user`) and the SSH port (`ansible_port`, when the inventory sets it).
- **Conflicts are checked before the first creation** (D5), so a refused host leaves nothing behind. Besides another host or login: a target with another credential, because the host would get a key the scanner does not use, or with another port. A task moved to another schedule is not a conflict: it stays there, and a note says so.
- **Alive test: "Consider Alive"** (open question 5). The target is one host that was just named. With a ping test, a host or a NAT that drops pings is reported dead and silently not scanned. The cost is a host that is off: it gives an empty report after a slow scan. `--alive-test` changes it.
- **Time zone: UTC**, unless `--timezone` says otherwise. An existing schedule in another time zone stops the onboarding of a new host.

`tests/test_onboard_script.py` checks this against a fake gvmd, through python-gvm's parser, and runs the playbook's command line under the real gvm-script.

## D9 - Guard the controller invocation (supersedes the free-form argv in D8)

An Ansible action plugin runs locally as the controller user. It validates the config file and accepts only the documented gvm-script command shape and script options. It keeps raw subprocess diagnostics and command arguments out of Ansible results. A custom executable or a second login, port, password or mode could override the settings that both sides depend on. The Compose option runs the same script in the official service with separate stdout and stderr. This closes open question 4 for the playbook.

## D10 - Refuse account adoption and validate SSH policy before reload (supersedes D4)

The role requires an unused local name or a root-owned record matching the name, UID and primary GID. It refuses root identities, supplementary groups and any sudo policy other than an explicit denial. Unix account names alone cannot prove ownership. It leaves files in user-controlled homes alone. A full sshd check must show only the root-owned key path, no external key command or trusted certificate authority, public-key authentication and disabled forwarding. The role checks each configured address against a temporary configuration in Include order and repeats the checks on the installed configuration before reloading. Failed validation restores the previous drop-in. A missing ownership record requires manual review, even after an interrupted creation.

## D11 - Prepare the credential before creating a scheduled task (extends D5 and D7)

The playbook checks the host before contacting gvmd. Check mode requests the full preview. Apply first requests only the credential, then configures the host. A second call requires the digest of the installed public key and repeats conflict checks before completing the objects. Missing or changed credentials abort this call. This is a consistency check across two calls. It does not authenticate the scanner. Standard one-call usage is preserved. No existing task is disabled or moved. Schedule differences are reported, including a different timezone on a same-name schedule. Differences in scanner, port list or scan configuration produce a note. Object conflicts call for manual review before any deletion. The standalone script also refuses the literal administrator login.

## D12 - Guide one host through the playbook (extends D9 and D11)

`./onboard init` prepares the two local files using exclusive creation. The controller now supplies the default gvm-script command when the inventory omits it. Explicit commands remain subject to D9. The guided setup accepts one scanner address. Operators can edit the inventory for multiple addresses or use existing files directly.

`preview` and `apply` require one host listed directly in `scan_targets`. The wrapper checks the name with Ansible before delegating to the same playbook, so an empty limit or a group name cannot silently change the requested scope. Preview passes `--check --diff`. SSH and sudo prompts stay with Ansible. The playbook remains available for full inventories.

## D13 - Skip unmanaged accounts at initial preflight (supersedes D10 for missing records)

When an otherwise compatible account exists without an ownership record, the initial playbook check returns `unmanaged`. Preview and apply warn the operator and end the play for that host before any Greenbone request. Other hosts continue. A skip alone does not fail the run or establish that the host is onboarded.

Only the initial check runs without a public key. The standalone role and the installation step require a key and repeat the check in the stricter `pre_install` phase. A missing record for an existing account at that point is a failure, so the playbook cannot finish scheduling after a skipped installation. Unsafe records, identity mismatches and other validation errors remain failures. Managed accounts retain normal rerun behavior.

## Open questions

1. **Key type and size.** Which keys can gvmd generate, and which host policies accept them?
2. **Daylight saving time.** Does a daily schedule keep its local start time across a clock change?
3. **Lifecycle.** How should explicit key rotation, rescheduling and removal work? See [manual removal](operations.md#recovery-and-removal) for now.

D9 covers credential configuration (question 4). D8 sets the alive test (question 5). The [Linux test matrix](../.github/workflows/ci.yml) covers Debian 12 and 13, Ubuntu 24.04 and Rocky Linux 9 (question 6).

## Upstream

The [proposal](upstream.md) covers the standalone script, its tests and usage instructions. The Ansible role and playbook stay here.
