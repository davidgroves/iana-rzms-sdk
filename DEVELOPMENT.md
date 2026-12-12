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

## Releases (GitHub Actions → PyPI + GHCR)

Publishing uses [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
(OIDC). No long-lived PyPI API token is stored in GitHub. The same tag also
publishes a pipeline CLI image to GHCR via `GITHUB_TOKEN`
(`ghcr.io/davidgroves/iana-rzms-sdk`).

### One-time PyPI setup

1. Log in to [https://pypi.org](https://pypi.org).
2. Add a trusted publisher under
   [Publishing](https://pypi.org/manage/account/publishing/) (a *pending
   publisher* before the first release).
3. Fill in:

   | Field | Value |
   |-------|-------|
   | PyPI project name | `iana-rzms-sdk` |
   | Owner | `davidgroves` |
   | Repository | `iana-rzms-sdk` |
   | Workflow name | `release.yml` |
   | Environment name | `pypi` |

4. The GitHub Environment `pypi` already exists on the repo and is
   referenced by [`.github/workflows/release.yml`](.github/workflows/release.yml).

### One-time GHCR setup

After the first successful `publish-ghcr` job:

1. Open
   [ghcr.io/davidgroves/iana-rzms-sdk](https://github.com/davidgroves/iana-rzms-sdk/pkgs/container/iana-rzms-sdk).
2. Set package visibility to **Public** (Packages → package settings).
3. Confirm the package is linked to this repository if GitHub did not auto-link it.

### Cut a release

1. Ensure `main` has the commit you want to ship.
2. Tag and push (no `v` prefix also works):

   ```bash
   git tag 0.1.0
   git push origin 0.1.0
   ```

3. The `Release` workflow builds on Python 3.15, checks that the tag matches the
   computed version (and is not a `+local` build), asserts `Typing :: Typed` /
   `py.typed`, publishes to PyPI via OIDC, and pushes a multi-arch
   (`linux/amd64`, `linux/arm64`) image to GHCR tagged as the full version,
   `major.minor`, and `latest` (with SBOM + provenance attestations).

There is no TestPyPI stage; releases go straight to PyPI and GHCR on tags.
`:latest` is only pushed on version tag refs (not from a non-tag
`workflow_dispatch`).

### Local container smoke

The GHCR image is **AlmaLinux 10 Micro** with uv-managed **Python 3.15.3**
(EL10 packages only ship 3.12).

```bash
docker build --build-arg VERSION=0.0.0+local -t iana-rzms-sdk:local .
docker run --rm iana-rzms-sdk:local --help
```

See [SECURITY.md](SECURITY.md) for vulnerability reporting and credential-handling guidance.

## Notes

- Runtime minimum remains Python 3.11; packaging uses 3.15.
- POSTs are never auto-retried (a timed-out update may already have created a
  change request). GETs retry on 429 / 502 / 503 / 504 and transport errors.
