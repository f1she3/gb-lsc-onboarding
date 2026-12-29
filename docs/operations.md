# Options and troubleshooting

## Inventory options

Set these in `inventory.ini`. Keep host names stable: Greenbone object names derive from them.

| Setting | Meaning |
|---|---|
| `ansible_host`, `ansible_user`, `ansible_port` | Host address, your SSH login, SSH port (default 22) |
| `scan_account_source` | Scanner IP as the host sees it, after NAT or VPN. Several: comma-separated, no spaces. If unsure, look in the host's SSH log. |
| `scan_account_user` | Scan account, default `gvmscan` |
| `lsc_onboarding_compose_file` | Greenbone's Compose file. Leave unset to use a local socket. |
| `lsc_onboarding_gvm_options` | Options for the Greenbone script, see below |
| `lsc_onboarding_gvm_script` | Replaces the default `gvm-script` command. Only the config path and the connection type (`socket`, `tls`, `ssh`) may change. Compose requires `socket`. |

`lsc_onboarding_gvm_options` accepts `--daily-at`, `--timezone`, `--prefix`, `--observer`, `--scan-config`, `--port-list`, `--scanner` and `--alive-test`:

```ini
lsc_onboarding_gvm_options=["--daily-at", "20:00", "--timezone", "Europe/Berlin"]
```

Use plain values in the `lsc_onboarding_*` settings: Ansible expressions (`{{ … }}`) are not expanded.

The scan keeps its local time when the clocks change.

These apply to new objects only. To reschedule an existing task, use the Greenbone web interface.

## Manual configuration

`init` never overwrites a file. To write them by hand:

```sh
(umask 077 && cp -n examples/inventory.example.ini inventory.ini)
(umask 077 && cp -n examples/gvm-tools.conf.example gvm-tools.conf.local)
```

`gvm-tools.conf.local` must belong to you with mode 0600. Write a literal `%` in the password as `%%`. For a local socket, set `socketpath`.

With Compose, the script runs in a temporary `gvm-tools` container as your user ID and group 1001. If it can't reach gvmd, check the socket's ownership and Docker's file sharing.

## Several hosts

Add one line per host under `[scan_targets]`, then run the playbook directly:

```sh
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml --check --diff
uv run ansible-playbook -i inventory.ini playbooks/onboard.yml
```

Hosts with the same prefix and time share a schedule and start together. Use different times if that is too much for the scanner.

## SSH and sudo

`-k` asks for the SSH password, `-K` for the sudo password, once for all hosts. If passwords differ, run hosts one at a time.

Check a new host key against a trusted source before accepting it. If a known key changed, stop and find out why.

## Account conflicts

`WARNING - Skipping` means the scan account exists without this tool's ownership record. Nothing was changed, on the host or in Greenbone. Either the account belongs to something else, or an earlier run was interrupted. Review it, or use another name for that host:

```ini
web-01 ansible_host=192.0.2.10 ansible_user=ops scan_account_user=gvmscan_ce
```

If Greenbone already has a credential with the old login, also change `--prefix` or the inventory name.

## SSH authentication failed

Compare the source address in the host's SSH log with `scan_account_source`. Then check for a ban: a full scan tries default logins over SSH, which can trigger fail2ban, sshguard or OpenSSH's `PerSourcePenalties`.

## Recovery and removal

After a failed run, fix the cause and rerun with the same inventory entry. A run that fails late can leave a credential or an account behind. Never write an ownership record by hand.

To remove a host, with the default paths:

1. In Greenbone, export any reports you need: deleting the task deletes them. Delete the task, then its target and credential. Keep the schedule if other tasks use it.
2. On the host, delete the `gvmscan` account, group and home directory, `/etc/ssh/authorized_keys/gvmscan`, `/etc/ssh/authorized_keys/.gvmscan.owner` and `/etc/ssh/sshd_config.d/gvmscan.conf`.
3. Run `sshd -t`, then reload sshd.
4. Remove the inventory line.
