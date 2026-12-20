# Operator guide

[Start with one host](../README.md#quick-start) · [Inventory options](#inventory-options) · [Troubleshooting](#troubleshooting) · [Recovery and removal](#recovery-and-removal)

The role targets Debian, Ubuntu and RHEL-family Linux hosts running OpenSSH. Windows, appliances, hypervisors and agent-based scans are outside its scope.

## Manual configuration

`./onboard init` handles local setup for one host. It stops if either file exists. To prepare the files by hand or fill in a missing file, run these commands from the repository root. They preserve existing copies.

```sh
uv sync --locked
(umask 077 && cp -n examples/inventory.example.ini inventory.ini)
(umask 077 && cp -n examples/gvm-tools.conf.example gvm-tools.conf.local)
```

Replace the example host, login and scanner address in `inventory.ini`. Fill in the `[gmp]` section of `gvm-tools.conf.local` and choose the connection below. Existing files must already have the correct permissions.

## Connecting to Greenbone

Use the [configuration template](../examples/gvm-tools.conf.example) for either connection. The controller user must own the regular file `gvm-tools.conf.local` with mode `0600`. Use a dedicated Greenbone **User** and verify its role in the web interface. The playbook can check the username but cannot determine its permissions. When editing the file by hand, write each literal `%` in the password as `%%`. At the `init` prompt, type the password exactly as usual.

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

Ansible prompts once per password for the whole run. If passwords differ across hosts, run `./onboard` separately for each name or pass `--limit` to `ansible-playbook`. The project requires ansible-core 2.19 or later, installed by `uv sync --locked`.

## Inventory options

Edit the `inventory.ini` created by `./onboard init` or copied from [the example](../examples/inventory.example.ini). Keep the inventory name stable because Greenbone uses it to find existing objects.

To change the first scan time, edit this line under `[scan_targets:vars]` **before the first apply**. Use a 24-hour time and an IANA time zone.

```ini
lsc_onboarding_gvm_options=["--daily-at", "20:00", "--timezone", "Europe/Berlin"]
```

For an existing task, change its schedule in the Greenbone web interface. Rerunning the playbook preserves its current schedule.

| Setting | Meaning |
|---|---|
| `ansible_host`, `ansible_user`, `ansible_port` | Host address, your SSH login and port. The port defaults to 22. |
| `scan_account_source` | One scanner IP or a comma-separated list of individual addresses without spaces. Check the host's SSH logs for the address after NAT or VPN routing. |
| `scan_account_user` | Dedicated scan account. Defaults to `gvmscan`. |
| `lsc_onboarding_gvm_options` | Accepts `--daily-at`, `--timezone`, `--prefix`, `--observer`, `--scan-config`, `--port-list`, `--scanner` and `--alive-test`. |
| `lsc_onboarding_gvm_script` | Optional. The controller supplies the standard command shown below. Only the config path and connection type may vary. Compose requires `socket`. Direct connections also support `tls` and `ssh`. |

```ini
lsc_onboarding_gvm_script=["gvm-script", "--config", "gvm-tools.conf.local", "socket", "scripts/onboard-ssh-host.gmp.py"]
```

Put connection details in the config file. The playbook supplies the login, port, public key and execution mode. Passing those again as options stops the run.

## Add more hosts

After confirming SSH authentication in the first report, add one line per host under `[scan_targets]`. Hosts with the same prefix and daily time share a schedule. If simultaneous starts would exceed capacity, choose different times for smaller groups before onboarding.

For one host, use `./onboard preview NAME` and `./onboard apply NAME`. The wrapper accepts only one name listed directly in `[scan_targets]`. It rejects patterns and groups.

For multiple hosts, run the playbook directly. Preview the complete inventory first.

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

### The wrapper cannot find my host

Use the name at the start of the inventory line. For `web-01 ansible_host=192.0.2.10 ansible_user=ops`, run `./onboard preview web-01`. Check that the line is under `[scan_targets]` and that no group has the same name.

### Account conflicts

If the scan account exists without the role's ownership record, preview and apply print `WARNING - Skipping` with the host and account names. This can happen after an interrupted installation or with accounts from earlier versions. Ansible skips that host before contacting Greenbone and continues with the other hosts. A skip alone returns exit code zero, even for a single host. **The skipped host was not onboarded by this run.**

Review the account with its administrator. To use a separate account, add an unused name to that host's line in `inventory.ini` and preview again.

```ini
web-01 ansible_host=192.0.2.10 ansible_user=ops scan_account_user=gvmscan_ce
```

If an existing Greenbone credential uses a different login, choose a distinct prefix or inventory name for a separate setup. Existing tasks keep running.

Accounts with matching records go through the usual checks on every rerun. An unsafe or mismatched record, incompatible identity, conflicting group or leftover files still cause an error. If ownership changes between previewing the account and installing the key during apply, installation stops. See [recovery and removal](#recovery-and-removal).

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
