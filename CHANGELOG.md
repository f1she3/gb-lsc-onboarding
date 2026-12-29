# Changelog

## Unreleased

## 0.1.0

The first version of `gb-lsc-onboarding` connects Linux hosts to an existing Greenbone Community Edition installation. Start with one host and [confirm SSH authentication](README.md#4-confirm-authentication) before expanding the inventory.

### Added

- Guided setup with `./onboard init`, a one-host preview and an explicit apply command.
- Linux onboarding for authenticated Greenbone checks, with a Compose or local controller, preview and create-only reruns.
- Account ownership, privilege and effective OpenSSH checks before installing a public key.
- Credential preparation before host setup and a public key consistency check before task creation.
- Isolated SSH tests on Debian 12 and 13, Ubuntu 24.04 and Rocky Linux 9. The guided workflow also runs on Debian 12 with a simulated manager.

### Compatibility

- Preview and apply now warn and skip hosts with an existing unmanaged scan account. Review the account or choose an unused name before retrying.
- The playbook accepts the documented gvm-script command shape and reserves login, port and mode options. It requires a controller-owned configuration file with mode `0600`.

### Limitations and recovery

- A skipped host alone returns exit code zero. Review warnings before treating an inventory as complete.
- Matching objects are reused. Existing tasks keep their schedules. Key rotation, rescheduling and removal remain manual.
- A failed apply can leave a credential or local account behind. Check [recovery and removal](docs/operations.md#recovery-and-removal) before retrying.
- Live verification covers one Greenbone installation and one Debian 12 host. The other distributions are tested in containers with no live scanner.
- Authentication must be confirmed in a Greenbone report. The automated test manager does not verify scanner logins.
