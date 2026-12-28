# Upstream proposal and release checks

For the Ansible playbook, start with the [quick start](../README.md#quick-start). This page is for contributors preparing a release.

## Proposed discussion for greenbone/gvm-tools

**Add a reusable GMP script for onboarding SSH-authenticated Linux hosts**

An operator preparing a daily authenticated check must keep a credential, a target, a schedule and a task consistent. Would a create-only example that prepares these objects and returns the manager-generated public key fit the [gvm-tools scripts collection](https://github.com/greenbone/gvm-tools/tree/main/scripts)?

The script takes one stable host name and one address, checks existing objects before creation and refuses conflicting links. A preview performs lookups only. An optional two-step workflow lets configuration management prepare the host before a new scheduled task exists. Host administration stays outside gvm-tools. The script uses the standard library and python-gvm. The proposal includes a [standalone test](../tests/test_ssh_onboarding.py) and the example below.

## Standalone script example

Prepare the manager objects for one Linux host you administer. Use a dedicated GMP account with the User role and an owner-only gvm-tools configuration. Run the preview first.

```sh
gvm-script --config gvm-tools.conf.local socket scripts/onboard-ssh-host.gmp.py web-01 192.0.2.10 --dry-run
```

The two required arguments are a stable name and one IP address or hostname. Put all script options after them. The default login is `gvmscan`, the default port is 22 and the daily time is 20:00 UTC. Use `--prefix` to separate namespaces. Existing objects are reused. The script never updates or deletes them.

Omit `--dry-run` to create missing objects. stdout carries the SSH public key when available. Status and conflict messages go to stderr. For managed deployments, first use `--credential-only`. After the host accepts that public key under its local SSH policy, use `--require-key-sha256` with the hexadecimal SHA-256 digest of the normalized public key line, including its comment and excluding the final newline. Completion stops if the credential has changed. Check authentication in the resulting report.

## Release checklist

- [ ] Run the [repository checks](../CONTRIBUTING.md#workflow) and the four Linux jobs. To reproduce one locally, build and run the test container from the repository root.

  ```sh
  docker build -f tests/integration/Dockerfile --build-arg DISTRO=debian:12-slim -t role-test .
  docker run --rm --hostname localhost --network none role-test
  uv run python tests/integration/compose_smoke.py
  ```

  The Compose smoke test uses the official tools image with a disposable fake manager. Docker must be able to mount the controller's temporary directory. These tests use no live scanner or production inventory. The Debian 12 job also runs the [guided acceptance test](acceptance.md).
- [ ] On a fresh Community Containers installation and an authorized disposable host, follow the README from scratch. Verify the original administrator still has access, each source restriction holds, forwarding is denied, the report confirms SSH authentication and a rerun changes nothing. Repeat on a second independent installation before approaching upstream. Record product versions and pass or fail outcomes only.
- [ ] Follow the [v0.1.0 release checks](release.md) and complete [the publication checklist](https://github.com/f1she3/gb-lsc-onboarding/issues/7). The repository can be public after one verified installation. Keep the pre-alpha notice until both are verified.
- [ ] After v0.1.0, start a [gvm-tools issue discussion](https://github.com/greenbone/gvm-tools#contributing). If the maintainers agree, propose only the standalone script, the usage entry and `tests/test_ssh_onboarding.py`. Use the upstream Ruff configuration and run the upstream unittest suite. No Ansible dependency is needed for those files.
