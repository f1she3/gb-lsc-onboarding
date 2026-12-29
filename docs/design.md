# Design

```mermaid
sequenceDiagram
    participant H as Host
    participant A as Ansible
    participant G as gvmd
    A->>H: Check access and sshd config
    A->>G: Create the credential
    G-->>A: Public key
    A->>H: Create the account, install the key
    A->>G: Create target, schedule and task
```

## Greenbone side

`scripts/onboard-ssh-host.gmp.py`, run by `gvm-script`.

- **gvmd generates the key.** The controller never sees the private half.
- **Create only.** Existing objects are reused as they are. A conflict (another host, login, credential, port) stops the run before anything is created. Differences in schedule, scanner, port list or scan config only print a note.
- **Two calls.** The first creates the credential. The second runs once the host accepts the key, and stops if the key has changed since.
- **Names**: `<prefix>-<name>-ssh`, `<prefix>-<name>`, `<prefix>-daily-<HHMM>`, `<prefix>-<name> authenticated`. The prefix defaults to `lsc`.
- **Alive test is "Consider Alive".** Otherwise a host that drops pings is silently not scanned. The cost is a slow, empty scan when the host is off.
- **Closed option list.** An action plugin runs the script and accepts only known options, so the inventory can't override the login, port or password. Raw errors stay out of Ansible's output.

## Host side

The `scan_account` role.

- **Defaults only, no `vars/`.** Role vars outrank the inventory and would silently drop a setting such as `scan_account_source`.
- **Root-owned key file.** In `~/.ssh/authorized_keys`, the account could remove its own `from=` restriction.
- **Password is `*`, not `!`.** Without PAM, sshd treats `!` as a locked account and refuses its key too.
- **Shell is bash.** Greenbone's checks use sh syntax.
- **Ownership record.** A root-owned file ties the account to its UID and GID. Without it, an existing account is left alone.
- **sshd config is checked before the reload**, for each scanner address, including `Match` rules from other files. If the check fails, the previous file is restored.
- **`restrict` and `PermitTTY no` are not set.** Some Greenbone checks ask for a terminal, and scans without one are untested.

## Out of scope

Windows, network devices, hypervisors, agents, privilege escalation.
