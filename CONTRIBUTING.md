# Contributing

```sh
uv sync
uv run pre-commit install
uv run pytest -q
uv run ruff check && uv run ruff format --check
uv run ansible-lint
uv run ansible-playbook -i examples/inventory.example.ini playbooks/onboard.yml --syntax-check
```

Container tests, as run in CI:

```sh
docker build -f tests/integration/Dockerfile --build-arg DISTRO=debian:12-slim -t role-test .
docker run --rm --hostname localhost --network none role-test
docker build -f tests/integration/acceptance.Dockerfile --build-arg UV_VERSION=0.13.13 -t onboarding-test .
docker run --rm --hostname localhost --network none onboarding-test
uv run python tests/integration/compose_smoke.py
```

## Rules

- English everywhere.
- [Conventional Commits](https://www.conventionalcommits.org), also for pull request titles: they become the squash commit. No tool attribution.
- No real data. Use `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `example.com` and zero UUIDs.
- No code reads, writes or prints a private key.
- Anything that weakens a host is off by default and listed in [docs/threat-model.md](docs/threat-model.md).
- A behaviour change needs a test. Update [docs/design.md](docs/design.md) if the design changes.
- `scripts/*.gmp.py` use only the standard library and python-gvm, and run with `gvm-script`.
- Don't bypass the hooks with `--no-verify`.
