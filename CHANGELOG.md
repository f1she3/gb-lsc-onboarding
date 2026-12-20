# Changelog

## Unreleased

### Added

- Guided setup with `./onboard init`, a one-host preview and an explicit apply command.
- Linux onboarding for authenticated Greenbone checks, with a Compose or local controller, preview and create-only reruns.
- Account ownership, privilege and effective OpenSSH checks before installing a public key.
- Credential preparation before host setup and a public key consistency check before task creation.
- Offline controller tests and a four-distribution container matrix.

### Compatibility

- Preview and apply now warn and skip hosts with an existing unmanaged scan account. Review the account or choose an unused name before retrying.
- The playbook accepts the documented gvm-script command shape and reserves login, port and mode options. It requires a controller-owned configuration file with mode `0600`.
