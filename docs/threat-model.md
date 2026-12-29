# Security

Whoever controls the scanner or gvmd can run commands as the scan account on every onboarded host. The account has no sudo and no password, but it can read what any local user can, and could exploit a local privilege escalation bug.

## Protections

- The private key stays in gvmd. Only the public key reaches the controller and the host.
- The key works only from `scan_account_source`. This doesn't help if the scanner itself is compromised.
- Public key login only. No forwarding, tunnels or X11.
- The key file belongs to root, and sshd ignores any other key source for this account.
- An existing account is never taken over. Extra groups or sudo rights stop the run.

## Your side

- Use a Greenbone account with the `User` role. The tool refuses the name `admin` but can't check the role.
- `gvm-tools.conf.local` holds the Greenbone password in plaintext. Protect it and its backups.
- Anyone who controls Docker or the Compose file on the controller can read that password.
- Keep gvmd's socket and port off untrusted networks.
- Delete the ownership record with the account: UIDs get reused.

## Settings that weaken a host

| Setting | Effect |
|---|---|
| `scan_account_allow_any_source: true` with no `scan_account_source` | The key works from any address. Only for networks that already restrict SSH. |
| `scan_account_sshd_service: ""` | sshd isn't reloaded and may keep its old rules. For tests. |
| Exempting the scanner in fail2ban or sshguard | Removes that protection for all traffic from the address. The tool never does this. |
