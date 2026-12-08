# Development

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.9+ (CI uses the latest setup-uv action)
- Git
- Optional: an RZMS OTE API token in `RZMS_OTE_TOKEN` for live smoke tests

## Setup

```bash
git clone git@github.com:davidgroves/iana-rzms-sdk.git
cd iana-rzms-sdk
uv sync --group dev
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

## Releases

1. Commit the release state on `main`.
2. Tag the commit (`0.1.0` or `v0.1.0`) and push the tag.
3. The `Release` workflow builds and publishes with PyPI Trusted Publishing.
   PyPI only accepts versions from tagged commits (no `+local` suffix).

Rehearse against TestPyPI with the workflow’s `workflow_dispatch` input
`target=testpypi` after registering the trusted publisher.

## Notes

- The GitHub repository may start private; PyPI publishing still works once the
  trusted publisher is configured.
- POSTs are never auto-retried (a timed-out update may already have created a
  change request). GETs retry on 429 / 502 / 503 / 504 and transport errors.
