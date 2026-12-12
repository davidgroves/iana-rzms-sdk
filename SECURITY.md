# Security Policy

## Supported versions

Only the latest release on PyPI receives security fixes.

## Reporting a vulnerability

Please report vulnerabilities privately via GitHub Security Advisories:

https://github.com/davidgroves/iana-rzms-sdk/security/advisories/new

Alternatively, contact the maintainer at git@fibrecat.org.

Do not open public issues for unpatched vulnerabilities involving API
tokens, root zone change requests, or PyPI publishing.

Please include reproduction steps, affected versions, and impact.
We aim to acknowledge reports within a few working days.

## Handling RZMS credentials

- Treat RZMS API tokens as high-value credentials: they can submit,
  approve, reject and withdraw root zone change requests.
- Prefer the `RZMS_TOKEN` environment variable (or a secrets manager)
  over `--token`, which is visible in process lists and shell history.
- Never enable `DEBUG` logging on shared systems without redaction:
  DEBUG logs full request/response bodies, which may include contact
  names, emails and addresses. Bearer tokens are always redacted.
- Use the OTE environment for testing; there is no default environment.
