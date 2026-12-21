# Contributing

These rules apply to every change, from anyone.

1. **English everywhere**: code, comments, documentation, commit messages, branch names, issues and pull requests.
2. **Conventional Commits**: `type(scope): summary`, imperative mood, with `type` one of `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`. Example: `fix(role): fail when sshd does not include its drop-in directory`. The commit-msg hook and CI refuse other headers.
3. **No real data, ever**: no real IP address, host name, tailnet name, user name, password, key or scan report, in code, tests, documentation or commit messages. Examples use the RFC 5737 ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), `example.com` and zero UUIDs. Gitleaks refuses private, CGNAT and tailnet addresses.
4. **No tool attribution in history**: commit messages carry no `Co-Authored-By` trailer for a tool or a bot, no "Generated with" line and no session link.
5. **Secure by default**: a safety setting is on unless a user turns it off explicitly, and every setting that weakens a host is documented in [docs/threat-model.md](docs/threat-model.md). Never weaken a host to make a scan pass.
6. **The private key stays in gvmd**: no code path reads, writes, uploads or prints a private key.
7. **Least privilege**: the GMP account is a dedicated `User`, never `admin`; the scan account has no password and no sudo.
8. **Never bypass the checks**: no `--no-verify`, no force-adding an ignored file. A finding is fixed, or the check is improved with a test.
9. **A behaviour change comes with a test**, and a design change with an entry in [docs/design.md](docs/design.md).
10. **Upstream-friendly Greenbone side**: `scripts/*.gmp.py` follow gvm-tools conventions (SPDX header, `__gmp__` entry point, runs with `gvm-script`), so they can be proposed to `greenbone/gvm-tools` unchanged.

## Workflow

```sh
uv sync
uv run pre-commit install
# change, then:
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run ansible-lint
uv run ansible-playbook -i examples/inventory.example.ini playbooks/onboard.yml --syntax-check
git commit -m "feat(script): create the credential with a gvmd-generated key"
```

Pull requests target `main`, stay small, and say what was tested and on which distributions.

Use a Conventional Commit header for the pull request title. GitHub uses that title for the squash commit on `main`. Keep the default title and empty commit body when merging. CI checks the title and every commit. Gitleaks scans the full history in a separate job even if another check fails.

See [the release checks and upstream proposal](docs/upstream.md) for the isolated Linux tests, Compose smoke test and live verification still needed.
