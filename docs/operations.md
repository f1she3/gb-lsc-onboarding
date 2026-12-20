# Operator guide

[Start with one host](../README.md#quick-start) · [Inventory options](#inventory-options) · [Troubleshooting](#troubleshooting) · [Recovery and removal](#recovery-and-removal)

The role targets Debian, Ubuntu and RHEL-family Linux hosts running OpenSSH. Windows, appliances, hypervisors and agent-based scans are outside its scope.

## Connecting to Greenbone

Use the [configuration template](../examples/gvm-tools.conf.example) for either connection. The controller user must own the regular file `gvm-tools.conf.local` with mode `0600`. Use a dedicated Greenbone **User** and verify its role in the web interface. The playbook can check the username but cannot determine its permissions. Write each literal `%` in the password as `%%`.

| Where you run Ansible | Connection settings |
|---|---|
| With the official Compose project | Set `lsc_onboarding_compose_file` in `inventory.ini`. Keep the template's socket path. Use the same Docker context and project as the running manager. |
| With direct access to the manager's Unix socket | Leave `lsc_onboarding_compose_file` commented out. Set `socketpath` in `gvm-tools.conf.local` to the local socket. |

Compose runs the script in a temporary `gvm-tools` container. It mounts the script and config read-only and uses your numeric user ID and the [image's group ID](https://github.com/greenbone/gvm-tools/blob/main/.docker/Dockerfile) of 1001. If access fails, check socket ownership, file sharing and user ID mapping. Keep file permissions restricted.

## SSH and sudo

Your administrative login installs the scanner's public key. Greenbone uses a different, unprivileged account for scans. Check the host fingerprint through a trusted channel before accepting it. **Stop if the fingerprint changes** and confirm the change with the host administrator.

| Your login needs | Flags for both playbook commands |
|---|---|
| SSH key and passwordless sudo | None |
| SSH key and a sudo password | `-K` |
| SSH password and passwordless sudo | `-k` |
| Both passwords | `-k -K` |

Ansible prompts once per password for the whole run. If passwords differ across hosts, use `--limit` to run one host at a time. The project requires ansible-core 2.19 or later, installed by `uv sync --locked`.

## Inventory options

Edit [the example](../examples/inventory.example.ini) in your local `inventory.ini` copy. Keep the inventory name stable because Greenbone uses it to find existing objects.

| Setting | Meaning |
|---|---|
| `ansible_host`, `ansible_user`, `ansible_port` | Host address, your SSH login and port. The port defaults to 22. |
| `scan_account_source` | One scanner IP or a comma-separated list of individual addresses without spaces. Check the host's SSH logs for the address after NAT or VPN routing. |
| `scan_account_user` | Dedicated scan account. Defaults to `gvmscan`. |
| `lsc_onboarding_gvm_options` | Accepts `--daily-at`, `--timezone`, `--prefix`, `--observer`, `--scan-config`, `--port-list`, `--scanner` and `--alive-test`. |
| `lsc_onboarding_gvm_script` | Keep the example structure. Only the config path and connection type may vary. Compose requires `socket`. Direct connections also support `tls` and `ssh`. |

Put connection details in the config file. The playbook supplies the login, port, public key and execution mode. Passing those again as options stops the run.

## Add more hosts

After confirming SSH authentication in the first report, add one line per host under `[scan_targets]`. Hosts with the same prefix and daily time share a schedule. If simultaneous starts would exceed capacity, choose different times for smaller groups before onboarding.

Preview the complete inventory by dropping `--limit web-01`.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --check --diff
```

Review the proposed changes, then apply them.

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml
```

## What a rerun does

The playbook checks access and SSH policy, prepares the credential, configures the host and verifies that the public key still matches. Only then can it create a new scheduled task. Group and sudo checks for a new scan account happen during apply.

For `web-01`, the example creates the credential `lsc-web-01-ssh`, target `lsc-web-01`, schedule `lsc-daily-2000` and task `lsc-web-01 authenticated`. Greenbone reuses matching objects. Review conflicts before retrying. Changing the inventory time does not move an existing task. The playbook reports differences in scanner, port list, scan configuration, schedule and time zone.

## Troubleshooting

### Account conflicts

The role refuses to adopt an existing account, group, home, key file or SSH drop-in. That includes accounts from earlier versions without the root-owned identity record. Have the administrator check the conflict. Choose an unused `scan_account_user` for a new account. If an existing Greenbone credential uses a different login, choose a distinct prefix or inventory name for a separate setup.

### SSH authentication failed

Check the host detail for `Auth-SSH-Success` and the report log for SSH login failures. Compare the source address in the host's SSH logs with `scan_account_source`. Ask the administrator to check for a ban or an incompatible SSH policy. Keep host protections in place.

## Recovery and removal

**After a failed run**, check which step failed. A host that fails preflight has no new Greenbone objects. A later failure can leave a credential, a partial account or other objects. Existing schedules continue to run. Confirm ownership, correct the problem and retry with the same inventory entry. Never fabricate an ownership record.

**To retire a host**, adapt these default paths if you changed the account or directories.

1. Detach the schedule from this host's task and preserve any reports you need.
2. Verify the identity in `/etc/ssh/authorized_keys/.gvmscan.owner`. Remove the dedicated public key and review active sessions.
3. Remove the dedicated account and group according to local policy. Remove only its managed SSH drop-in and ownership record. Validate the full SSH configuration before reloading the service.
4. Remove the Greenbone task, then its unused target and credential. Keep any schedule still referenced by another task. Remove the inventory entry.

See the [threat model](threat-model.md) for security assumptions and the [design notes](design.md) for implementation details.
