# First-run acceptance

## What CI verifies

The Debian 12 job runs the guided workflow as an unprivileged operator with sudo inside a disposable container. The test answers the real setup prompts, checks both file modes, previews, applies and applies again. It checks the account, public key restriction, SSH policy and manager object creation. A skipped host fails this test even when the command exits successfully.

The test uses a local Ansible connection and a simulated manager on a Unix socket. The image has no service manager, so the role skips the SSH reload. The test does not establish that a real Greenbone installation can authenticate.

To reproduce the job, build from the repository root. Use the same `UV_VERSION` as [CI](../.github/workflows/ci.yml). Keep the image disposable and do not mount host files or sockets.

```sh
docker build -f tests/integration/Dockerfile -t role-test .
docker build --build-arg UV_VERSION=0.13.13 -f tests/integration/acceptance.Dockerfile -t onboarding-test .
docker run --rm --hostname localhost --network none onboarding-test
```

## Live verification

The first installation is required before the repository becomes public, still marked pre-alpha. The second is required for v0.1.0.

Use the [README](../README.md#quick-start) as the operator guide. Complete the table for two independent Community Edition installations, each with a fresh disposable host. Two hosts on one manager cover only one installation. Record product versions and pass or fail outcomes in [#3](https://github.com/f1she3/gb-lsc-onboarding/issues/3). Leave unverified cells pending. Keep inventories, logs, addresses, account names, keys and reports out of the issue.

| Evidence | Installation A | Installation B |
|---|---|---|
| Manager, scanner and host OS versions | gvmd 26.46.0 (GMP 22.7), ospd-openvas 22.10.6, openvas 23.51.0, Debian 12.15 with OpenSSH 9.2p1 | Pending |
| Operator completed setup from the README and confirmed the scanner source as seen by the host | Pass | Pending |
| Preview identified the expected host and proposed objects without changes or a skip | Pass | Pending |
| First apply created one credential, target, schedule and task with the intended relationships | Pass | Pending |
| Original administrative access still works and the scan account has the intended source and forwarding restrictions | Pass | Pending |
| An authorized report confirms SSH authentication for the expected host | Pass | Pending |
| Second apply reached completion with zero host changes and reused the same objects | Pass | Pending |

Installation A was verified on 2026-12-28 at commit `2488d45`, with a fresh Compose project and a disposable virtual machine. The Greenbone account was created from the gvmd command line instead of the web interface. Forwarding and source restrictions were tested with a temporary key under the installed restrictions, because the manager keeps the private key.

If the source address is uncertain, check the peer address in the host's SSH service log for a known scanner connection with the administrator. The controller and scanner may have different addresses. Leave this check pending if the address cannot be confirmed.

Treat a skip, an interrupted setup or missing authentication evidence as incomplete. Record any documentation gaps using fictive examples. Follow [recovery and removal](operations.md#recovery-and-removal) for cleanup.
