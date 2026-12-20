# AGENTS.md

Read [CONTRIBUTING.md](CONTRIBUTING.md) before any change: its rules bind every change, and hooks and CI enforce them. Decisions and status: [docs/design.md](docs/design.md). Security model: [docs/threat-model.md](docs/threat-model.md).

## Layout

- `scripts/onboard-ssh-host.gmp.py`: Greenbone side, a gvm-tools script run with `gvm-script` (`main(gmp, args)`, `__gmp__` entry point). Its docstring is the contract that `playbooks/onboard.yml` relies on: stdout carries the public key only, stderr one status line per object.
- `roles/scan_account/`: host side, an Ansible role. Every setting lives in `defaults/main.yml`, prefixed `scan_account_`. Never add `vars/` (D3).
- `onboard` runs `scripts/onboard.py` for guided local setup and one-host preview or apply.
- `playbooks/onboard.yml` wires both sides. `examples/inventory.example.ini` is fictive.
- `tests/`: offline. Guards that parse the role and the scripts, and the script run against `tests/fake_gvmd.py`, a stand-in for gvmd.

## Commands

    uv sync && uv run pre-commit install
    uv run pytest -q
    uv run ruff check && uv run ruff format --check
    uv run ansible-lint
    uv run ansible-playbook -i examples/inventory.example.ini playbooks/onboard.yml --syntax-check

## Easy to break

- Commit messages: Conventional Commits, in English, with no `Co-Authored-By`, "Generated with" or session line. Never `--no-verify`.
- Data: RFC 5737 addresses, `example.com` and zero UUIDs only, in tests too. Gitleaks rejects private, CGNAT and tailnet addresses.
- No code reads, writes or prints a private key. `tests/test_script.py` rejects `private_key` in script code.
- Scripts stay upstreamable to `greenbone/gvm-tools`: SPDX header on line 3, standard library and python-gvm only.
- A setting that weakens a host is off by default and documented in the threat model.
- A behaviour change needs a test. A design change adds a numbered entry to docs/design.md that supersedes the old one and doesn't rewrite it.
