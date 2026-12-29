# Changelog

## 0.1.0

First release.

- `./onboard init`, `preview` and `apply` set up a daily authenticated scan of a Linux host.
- Works with Greenbone's Compose project or a local gvmd socket.
- Tested live on Debian 12, and in containers on Debian 13, Ubuntu 24.04 and Rocky Linux 9.

Known limits:

- A host whose scan account already exists is skipped, with exit code 0.
- Key rotation, rescheduling and removal are manual.
- A failed apply can leave a credential or an account behind. See [recovery](docs/operations.md#recovery-and-removal).
