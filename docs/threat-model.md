# Threat model

The controller runs Ansible, the Greenbone manager (`gvmd`) holds the scan credentials, and the scanner connects to each Linux host over SSH. A compromise of the scanner or manager can expose every onboarded host to commands run as its scan account.

## Who has access

| Identity | Access | What to verify |
|---|---|---|
| Ansible operator | Administrative SSH access with sudo on the managed hosts | Trust the controller, inventory, executable search path and SSH host fingerprints. |
| Greenbone account | Creates credentials, targets, schedules and tasks | Assign the **User** role. A username alone cannot prove the account has limited privileges. |
| Scan account | Runs unprivileged commands and reads locally accessible data | Check the account's identity, group membership, sudo policy and any other local authorization systems. |

`./onboard init` asks for the Greenbone password with terminal echo disabled and stops if it cannot hide input. It saves the password in plaintext in `gvm-tools.conf.local`. The controller user owns both local files with mode `0600`. Protect local backups as well. Compose mounts it and the script read-only into a temporary container. Trust the Compose project and Docker administrators with those credentials. Keep the manager's socket and management port off untrusted networks.

## What protects each host

- **Keys.** The manager generates the key pair and retains the private key. The controller installs only the public key in a root-owned file. The SSH policy excludes user-controlled key files, external key commands and trusted user certificate authorities.
- **Source addresses.** The key's `from=` restriction limits where it can be used. The role checks the effective SSH settings for each configured IP. An attacker on the scanner itself may still use the permitted address.
- **Account ownership.** A root-owned record binds the name to the user and group IDs. At initial preflight the playbook [warns and skips an unmanaged account](operations.md#account-conflicts) without adopting it. A missing record during installation, an invalid record, supplementary groups, sudo grants and inconclusive sudo checks remain errors. Remove stale records when retiring accounts because numeric IDs can be reused.
- **Login restrictions.** The account has no usable password. SSH requires a public key and disables forwarding, tunnels and X11. The account can still run commands and may be affected by local privilege escalation flaws.

## Exceptions and risks

| Exception | Risk |
|---|---|
| `scan_account_allow_any_source: true` with an empty source | The key works from any address. Only consider this if the address is unknown and the network already restricts SSH to the scanner. The role checks one representative address. |
| Empty `scan_account_sshd_service` | Skips the reload. Reserve this for isolated tests with no running daemon. The running service may otherwise retain an older policy. |
| A manual scanner exemption in fail2ban or sshguard | Default credential checks can trigger a ban. Exempting an address removes that protection for all traffic from it. The playbook leaves ban policies and existing bans intact. |

## If setup fails

A failure after credential preparation can leave a credential or local account behind. Existing tasks can still run. Follow [recovery and removal](operations.md#recovery-and-removal) and keep host protections in place.

Only a [scan report](../README.md#4-confirm-authentication) confirms that the scanner logged in. See [design decisions D9–D13](design.md) for the checks the playbook performs.
