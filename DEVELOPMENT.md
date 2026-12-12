# Development

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.9+ (CI uses the latest setup-uv action)
- Git
- Optional: an RZMS OTE API token in `RZMS_OTE_TOKEN` for live smoke tests

### Python versions

- **Runtime minimum:** Python **3.11** (`requires-python = ">=3.11"` in
  `pyproject.toml`). End users can install and run on 3.11+.
- **Development / packaging:** Python **3.15** via [`.python-version`](.python-version).
  `uv sync` and local builds use that version.
- **Type checking:** `ty` is configured for the 3.11 language floor so we do not
  accidentally rely on newer syntax. Ruff `target-version` is `py311` for the
  same reason.
- **Typing in releases:** the wheel ships `py.typed` and declares the
  `Typing :: Typed` classifier on PyPI.

## Setup

```bash
git clone git@github.com:davidgroves/iana-rzms-sdk.git
cd iana-rzms-sdk
uv sync --group dev   # uses Python 3.15 from .python-version
uv run pre-commit install
```

## Day-to-day commands

```bash
# Format
uv run ruff format src tests

# Lint
uv run ruff check src tests

# Type check
uv run ty check

# Tests (default: skip network + live markers)
uv run pytest -m "not network and not live"

# Coverage gate (95% branch)
uv run pytest -m "not network and not live" --cov=iana_rzms_sdk --cov-branch --cov-report=term-missing

# Spec drift (downloads the published OpenAPI document)
uv run pytest -m network

# Live OTE smoke (read-only + dry-run only)
RZMS_OTE_TOKEN=rzms_... uv run pytest -m live
```

`pre-commit` runs ruff format, ruff lint (with `--fix`), and `ty check` on commit.

## Layout

```
src/iana_rzms_sdk/
  __init__.py      # public exports
  _client.py       # RzmsClient / AsyncRzmsClient
  _core.py         # request plans, parsing, retry policy
  _logging.py      # logger + token redaction
  models.py        # pydantic models / enums
  errors.py        # exception hierarchy
  dnssec.py        # DS record helpers
  cli.py           # `rzms` console script
  py.typed
tests/
.github/workflows/
```

Models are hand-written from the OpenAPI schemas. Prefer readable names
(`Domain`, `TrustAnchor`) over generated names
(`getDomain_200_response_…`). Request models forbid unknown fields; response
models ignore unknown fields and keep unrecognized enum values as strings.

## Versioning

The package version is derived from git tags via `uv-dynamic-versioning`:

- On tag `0.1.0` (or `v0.1.0`): version is `0.1.0`
- On a later commit: version is `<last-tag>+<commit>` (e.g. `0.1.0+49de33d`)

Check the version that would be used:

```bash
uvx uv-dynamic-versioning
uv run rzms --version
```

## Releases (GitHub Actions → PyPI)

Publishing uses [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
(OIDC). No long-lived PyPI API token is stored in GitHub.

### One-time PyPI setup

1. Log in to [https://pypi.org](https://pypi.org) (and optionally
   [https://test.pypi.org](https://test.pypi.org)).
2. Because the project is not on PyPI yet, add a **pending publisher**:
   - PyPI: [Publishing → Pending publisher](https://pypi.org/manage/account/publishing/)
   - TestPyPI: [https://test.pypi.org/manage/account/publishing/](https://test.pypi.org/manage/account/publishing/)
3. Fill in:

   | Field | Value |
   |-------|-------|
   | PyPI project name | `iana-rzms-sdk` |
   | Owner | `davidgroves` |
   | Repository | `iana-rzms-sdk` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` (or `testpypi` on TestPyPI) |

4. GitHub Environments `pypi` and `testpypi` already exist on the repo and are
   referenced by [`.github/workflows/release.yml`](.github/workflows/release.yml).

### Cut a release

1. Ensure `main` has the commit you want to ship.
2. Tag and push (no `v` prefix also works):

   ```bash
   git tag 0.1.0
   git push origin 0.1.0
   ```

3. The `Release` workflow builds on Python 3.15, checks that the tag matches the
   computed version (and is not a `+local` build), asserts `Typing :: Typed` /
   `py.typed`, then publishes to PyPI via OIDC.

Rehearse first with **Actions → Release → Run workflow → testpypi**.

See [SECURITY.md](SECURITY.md) for vulnerability reporting and credential-handling guidance.

## Notes

- Runtime minimum remains Python 3.11; packaging uses 3.15.
- POSTs are never auto-retried (a timed-out update may already have created a
  change request). GETs retry on 429 / 502 / 503 / 504 and transport errors.
