# Contributing to NTNRT

Thank you for your interest in contributing!

## Development Setup

```bash
# Clone and create a virtual environment
git clone https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer.git
cd Narrative-to-Neutral-Report-Transformer
python -m venv .venv
source .venv/bin/activate

# Install with dev dependencies, the language model included
pip install -e ".[dev]"
```

## Running Tests

```bash
pytest                        # run all tests with coverage
pytest tests/passes/          # tests for individual passes
pytest tests/test_fact_integrity.py   # the "no new facts" promise
pytest -k "test_name"         # filter by name
```

Set `NTNRT_REQUIRE_NLP_MODEL=1`, as CI does, to make a missing language model an error instead of a skip.

If you change how events, speakers or rewrites are produced, add a case to `tests/test_fact_integrity.py`. The report must never say more than the narrator did.

Coverage is reported automatically. Keep it green before submitting a PR.

## Code Style

```bash
ruff check ntnrt/ tests/   # lint (what CI runs)
ruff format .     # format (line-length 100, target py311)
mypy ntnrt/        # type check (has existing errors; do not add new ones)
```

All public functions require type hints and docstrings on non-obvious logic.

## Commit Format

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
type(scope): short description
```

**Types:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`
**Scope:** module or area affected (e.g. `pipeline`, `cli`, `tests`)

Examples:
- `feat(pipeline): add legal hygiene pass`
- `fix(cli): handle empty input gracefully`
- `docs: update CONTRIBUTING.md`

## PR Process

1. Fork the repo and create a branch: `git checkout -b feat/your-feature`
2. Make changes with tests alongside implementation.
3. Run `pytest` and `ruff check ntnrt/ tests/` — both must pass.
4. Open a PR with a clear title (conventional commit format) and description.
5. Address review comments promptly.

PRs without tests for new functionality will not be merged.

## Releasing

1. Set `__version__` in `ntnrt/__init__.py`, the only place that holds it, and the address in the README.
2. Write what changed for users in `CHANGELOG.md`, with the date.
3. Once that is merged, tag the commit on `main` and push the tag: `git tag v0.4.0 && git push origin v0.4.0`.

GitHub then builds the package, installs it in empty Linux and Windows environments, runs the README example there, and only then publishes the release.
