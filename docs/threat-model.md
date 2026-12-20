# Threat model

## Assets

- The private keys of the scan credentials, in gvmd's credential store. Together they open every onboarded host as the scan account.
- The scan account on each host: an unprivileged login that reads what any local user can read.
- The GMP account the script uses, which can create credentials, targets, schedules and tasks.

## Trust boundaries

The scanner host (gvmd and the scanner), the network between the scanner and the hosts, each scanned host, and the controller that runs Ansible.

## Threats and mitigations

| Threat | Mitigation | Residual risk |
|---|---|---|
| A private key leaks from the controller | No private key exists outside gvmd (D1) | None on the controller |
| The key is used from another machine | `from=` with the scanner's addresses, required by default (D4) | An attacker on the scanner host itself |
| The scan account adds a key or drops `from=` | The key file belongs to root (D4) | None from the account |
| The scan account is used as a pivot | No forwarding, tunnel or X11 for that account (D4) | It still runs commands, by design |
| The scan account gains privileges | No sudo, no extra group, no usable password (D4) | Local privilege escalation flaws, which the scan is there to find |
| Password guessing against the scan account | Public key authentication only, for that account (D4) | The host's own policy for other accounts |
| The GMP account is abused | Dedicated account with the `User` role, never `admin`; create-only by default (D5) | It can create scan objects |
| The scanner host is compromised | Out of this tool's reach: it holds every scan key by design. Harden it, and keep gvmd's socket and GMP port off the network | Read access to every onboarded host as the scan account |

## Settings that weaken it, and when to accept them

- `scan_account_allow_any_source: true`: the key works from any address. Only when the scanner's address cannot be known, and the network already restricts SSH to the scanner.
- An exemption for the scanner's address in an SSH ban tool (fail2ban, sshguard): the default-credential checks of "Full and fast" (families Brute force attacks and Default Accounts) otherwise get the scanner banned in the middle of a scan. The exemption covers only the scanner's address, which already holds every scan key. An existing ban is not lifted by the exemption.

- An empty `scan_account_sshd_service` skips the service reload. Reserve this for isolated role tests where no daemon is running. On a real host, on-disk settings may differ from the policy in memory.

## Controller and account checks

- The inventory, controller, Compose project and executable search path must be trusted. The config must be controller-owned, mode `0600`, and contain a dedicated GMP user's credentials. An account's actual Greenbone permissions must be checked by the operator. Compose grants the disposable service read access to that file and to the public script. Docker administrators are trusted.
- The role requires a dedicated local identity and a root-owned ownership record for reuse. It rejects unexpected supplementary groups, direct sudo grants and inconclusive sudo checks. Review local authorization systems outside sudo separately. Reused numeric IDs after manual account deletion are a residual risk. Remove stale ownership records during retirement.
- The role checks each configured scanner IP against OpenSSH's effective policy. The any-source exception uses a representative address and cannot prove policy for all possible clients. Actual network reachability, host key policy and login success still require independent confirmation.
- Failure after credential preparation can leave an unused credential or local account. A pre-existing scheduled task remains active. See the README for recovery. Never weaken a host policy to make a failed preflight pass.
