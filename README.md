# gb-lsc-onboarding

[![CI](https://github.com/f1she3/gb-lsc-onboarding/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/f1she3/gb-lsc-onboarding/actions/workflows/ci.yml)

Sets up authenticated SSH scans of Linux hosts in Greenbone Community Edition.

On the host, Ansible creates a `gvmscan` account: no sudo, no password, one SSH key usable only from the scanner's IP. In Greenbone, it creates the credential, target, schedule and task. gvmd generates the key and keeps the private half. Reruns leave matching objects alone.

![Terminal output of a preview, a first apply and a rerun](docs/demo.svg)

## Requirements

- Greenbone Community Containers with synced feeds, or access to gvmd's socket
- a Greenbone account with the `User` role, not admin
- SSH access with sudo to the host
- [uv](https://docs.astral.sh/uv/) on the machine running this, as a non-root user

## Usage

```sh
./onboard init
./onboard preview web-01
./onboard apply web-01
```

`init` asks for your settings and writes `inventory.ini` and `gvm-tools.conf.local`, which holds the Greenbone password in plaintext (mode 0600). `preview` changes nothing. `apply` configures the host and schedules a daily scan, by default at 20:00 Europe/Berlin. Change the time in `inventory.ini` before the first apply.

Add `-K` if sudo needs a password, `-k` if SSH does.

After the first scan, check **Hosts > Auth** in the report for SSH success.

If `gvmscan` already exists and this tool didn't create it, the host is skipped with a warning and exit code 0.

## Status

Tested against a live Greenbone (gvmd 26.46) with a Debian 12 host. Debian 13, Ubuntu 24.04 and Rocky Linux 9 are tested in containers, without a scanner. Key rotation and host removal are manual.

[Options and troubleshooting](docs/operations.md) · [Security](docs/threat-model.md) · [Design](docs/design.md) · [Contributing](CONTRIBUTING.md)

GPL-3.0-or-later. Not affiliated with Greenbone AG.
