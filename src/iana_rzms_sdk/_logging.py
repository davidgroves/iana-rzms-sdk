"""Logging helpers and token redaction for the RZMS SDK."""

from __future__ import annotations

import logging
import re
from typing import Any

LOGGER_NAME = "iana_rzms_sdk"
logger = logging.getLogger(LOGGER_NAME)

_BEARER_RE = re.compile(r"(?i)(Bearer\s+)(\S+)")
_TOKEN_VALUE_RE = re.compile(r"(rzms_[A-Za-z0-9_-]+)")


def mask_token(token: str) -> str:
    """Return a redacted form of an API token for safe display."""
    if not token:
        return "***"
    if token.startswith("rzms_") and len(token) > 10:
        return f"rzms_{token[5:8]}****{token[-3:]}"
    if len(token) > 8:
        return f"{token[:3]}****{token[-3:]}"
    return "***"


def mask_text(text: str) -> str:
    """Redact bearer credentials and rzms_ tokens in free-form text."""

    def _mask_bearer(match: re.Match[str]) -> str:
        return f"{match.group(1)}{mask_token(match.group(2))}"

    def _mask_token(match: re.Match[str]) -> str:
        return mask_token(match.group(1))

    masked = _BEARER_RE.sub(_mask_bearer, text)
    return _TOKEN_VALUE_RE.sub(_mask_token, masked)


def mask_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Return a copy of headers with Authorization values redacted."""
    if not headers:
        return {}
    masked: dict[str, Any] = {}
    for key, value in headers.items():
        if str(key).lower() == "authorization":
            masked[key] = mask_text(str(value))
        else:
            masked[key] = value
    return masked


def redact_for_log(obj: Any) -> Any:
    """Recursively redact token-like values for DEBUG logging."""
    if isinstance(obj, str):
        return mask_text(obj)
    if isinstance(obj, dict):
        result: dict[Any, Any] = {}
        for key, value in obj.items():
            key_lower = str(key).lower()
            if key_lower in {"authorization", "token", "api_token", "apitoken"}:
                result[key] = mask_token(str(value)) if value is not None else value
            else:
                result[key] = redact_for_log(value)
        return result
    if isinstance(obj, list):
        return [redact_for_log(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(redact_for_log(item) for item in obj)
    return obj
