# iana-rzms-sdk

Typed Python SDK and pipeline-friendly CLI for the
[IANA Root Zone Management System (RZMS) API](https://www.iana.org/help/rzm-api).

This is an **independent** client implementation. It is not affiliated with
IANA, PTI, or ICANN. The authoritative API reference is the
[RZMS TLD Manager API documentation](https://iana-org.github.io/rzm-api/).

Status: **Alpha**. Live success payloads against OTE have not yet been verified
in this repository; models follow the published OpenAPI spec (rewritten
2026-12-03).

## Install

```bash
pip install iana-rzms-sdk
# or
uv add iana-rzms-sdk
```

**Minimum runtime Python: 3.11.** The package is typed (`py.typed` and the
PyPI `Typing :: Typed` classifier). Development and packaging use Python 3.15;
CI still tests 3.11 through 3.15.

Source: [github.com/davidgroves/iana-rzms-sdk](https://github.com/davidgroves/iana-rzms-sdk).
Releases are published to PyPI from GitHub Actions via Trusted Publishing, and
a pipeline CLI image is published to
[GHCR](https://github.com/davidgroves/iana-rzms-sdk/pkgs/container/iana-rzms-sdk).

## Credentials

1. Complete identity verification and enable 2FA in RZMS.
2. Create an API token under **Settings → Password & Authentication**.
3. Use OTE credentials from [https://rzm-ote.iana.org](https://rzm-ote.iana.org)
   for testing. Production is [https://rzm.iana.org](https://rzm.iana.org).

Never commit tokens. Prefer environment variables in pipelines.

## Library quickstart

```python
from iana_rzms_sdk import (
    DomainUpdate,
    Environment,
    RzmsClient,
    TrustAnchor,
    TrustAnchorChanges,
    TrustAnchorUpdate,
    SigningAlgorithm,
    DigestType,
)

with RzmsClient(token="rzms_...", environment=Environment.OTE) as client:
    domains = client.list_domains()
    domain = client.get_domain(domains[0])

    update = DomainUpdate(
        trust_anchors=TrustAnchorChanges(
            add=[
                TrustAnchorUpdate(
                    algorithm=SigningAlgorithm.ECDSAP256_SHA256,
                    key_tag=12345,
                    digest_type=DigestType.SHA256,
                    digest="abcdef0123456789",
                )
            ]
        )
    )
    # Or build from a DS presentation string:
    # TrustAnchor.from_ds_record("12345 13 2 abcdef0123456789")

    preview = client.preview_domain_update(domains[0], update)
    created = client.update_domain(domains[0], update)
```

`AsyncRzmsClient` mirrors the same methods with `async`/`await`.

There is **no default environment**. You must pass `Environment.OTE`,
`Environment.PRODUCTION`, or an absolute base URL ending in `/v1`.

## CLI (`rzms`)

The package installs a `rzms` console script for non-interactive use in
pipelines.

- Success data: JSON on **stdout**
- Logs: **stderr**
- Credentials: `--token` / `RZMS_TOKEN`, `--environment` / `RZMS_ENVIRONMENT`

```bash
export RZMS_TOKEN=rzms_...
export RZMS_ENVIRONMENT=ote

rzms domains list
rzms domains get example
rzms domains update example --file update.json          # dry-run (default)
rzms domains update example --file update.json --submit # real submit

rzms requests list --status OPEN
rzms requests get RAA1234567
rzms requests approve RAA1234567 --comment "ok" --submit
rzms requests reject RAA1234567 --comment "no" --submit
rzms requests withdraw RAA1234567 --submit
```

### Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Usage / local validation (bad args, missing token, invalid JSON) |
| 2 | Auth failure (401 / 403 / 426) |
| 3 | Client / resource failure (404 / 409 / 422 / …) |
| 4 | Transient / server / transport failure |
| 5 | Unexpected internal error |

### Logging

| Level | Use |
|-------|-----|
| CRITICAL (`crit`) | Process cannot continue (auth failures, missing config) |
| WARNING (`warn`) | Continuing, but something likely failed (retries, degraded parses) |
| INFO | Successes and normal progress |
| DEBUG | Full per-request log (tokens always redacted; may contain contact PII — do not share unredacted) |

```bash
rzms --log-level debug domains list
# or
export RZMS_LOG_LEVEL=debug
```

Custom base URLs (`--base-url` / `environment="https://…"`) must use HTTPS; plain HTTP is accepted only for localhost test doubles. If you supply your own `httpx` client, do not disable TLS verification.

## Container (GHCR)

Version tags publish `ghcr.io/davidgroves/iana-rzms-sdk` (multi-arch
`linux/amd64` and `linux/arm64`). The image entrypoint is `rzms`; mount a
workspace at `/work` when you need `--file` inputs.

```bash
docker pull ghcr.io/davidgroves/iana-rzms-sdk:0.1.1

docker run --rm \
  -e RZMS_TOKEN \
  -e RZMS_ENVIRONMENT=ote \
  -v "$PWD:/work" -w /work \
  ghcr.io/davidgroves/iana-rzms-sdk:0.1.1 \
  domains list
```

GitHub Actions example:

```yaml
- name: List domains (OTE)
  env:
    RZMS_TOKEN: ${{ secrets.RZMS_TOKEN }}
    RZMS_ENVIRONMENT: ote
  run: >
    docker run --rm
    -e RZMS_TOKEN
    -e RZMS_ENVIRONMENT
    -v "$PWD:/work" -w /work
    ghcr.io/davidgroves/iana-rzms-sdk:0.1.1
    domains list
```

Mutating commands still require `--submit` (same as the installed CLI).

## Errors

Library callers catch `RzmsError` subclasses such as `AuthenticationError`,
`ValidationError`, `RateLimitError`, and `TransportError`. API errors carry
RFC 9457 problem details when present (`title`, `detail`, `trace_id`, …).

## Spec target

Built against RZMS TLD Manager API **3.1.0** as published at
[iana-org.github.io/rzm-api](https://iana-org.github.io/rzm-api/), including the
2026-12-03 document rewrite (wrapped list responses, updated DNSSEC algorithm
spellings, RFC 9457 errors).

## Related work

[iana-org/rzm-client](https://github.com/iana-org/rzm-client) is a useful
interactive CSV-oriented CLI. This SDK does not depend on it; DS-record
conversion and token-redaction ideas were re-implemented here for a typed,
pipeline-oriented package.

## License

MIT. See [LICENSE](LICENSE).
