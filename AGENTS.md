# AGENTS.md

Rules and commands: [CONTRIBUTING.md](CONTRIBUTING.md). Design: [docs/design.md](docs/design.md). Security: [docs/threat-model.md](docs/threat-model.md).

- `onboard` runs `scripts/onboard.py`: setup, then preview or apply for one host.
- `playbooks/onboard.yml` drives both sides.
- `scripts/onboard-ssh-host.gmp.py`: Greenbone side. The playbook relies on its docstring: stdout carries only the public key, stderr one line per object.
- `roles/scan_account/`: host side. All settings are in `defaults/main.yml`, prefixed `scan_account_`. Never add `vars/`.
- `tests/`: offline, with `tests/fake_gvmd.py` standing in for gvmd.

Easy to break:

- Gitleaks rejects private, CGNAT and tailnet addresses, in tests too.
- `tests/test_script.py` rejects `private_key` in `scripts/*.gmp.py`, and wants the SPDX header on line 3.
- Keep docs and comments short. Comment only what the code can't say.
