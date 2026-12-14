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
