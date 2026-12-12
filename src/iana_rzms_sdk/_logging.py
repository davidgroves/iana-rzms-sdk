"""Logging helpers and token redaction for the RZMS SDK."""

from __future__ import annotations

import logging
import re
from typing import Any

LOGGER_NAME = "iana_rzms_sdk"
logger = logging.getLogger(LOGGER_NAME)

_BEARER_RE = re.compile(r"(?i)(Bearer\s+)(\S+)")
_TOKEN_VALUE_RE = re.compile(r"(rzms_[A-Za-z0-9_-]+)")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "token",
        "api_token",
        "apitoken",
        "api-key",
        "api_key",
        "password",
        "secret",
        "client_secret",
    }
)


def sanitize_for_log(value: Any) -> str:
    """Return a single-line string safe for log records (no CRLF forging)."""
    text = str(value)
    return text.replace("\r", "\\r").replace("\n", "\\n")


def mask_token(token: str) -> str:
    """Return a fully redacted placeholder; never reveal token fragments."""
    _ = token
    return "***"


def mask_text(text: str) -> str:
    """Redact bearer credentials, rzms_ tokens and JWTs in free-form text."""

    def _mask_bearer(match: re.Match[str]) -> str:
        return f"{match.group(1)}***"

    masked = _BEARER_RE.sub(_mask_bearer, text)
    masked = _TOKEN_VALUE_RE.sub("***", masked)
    return _JWT_RE.sub("***", masked)


def mask_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Return a copy of headers with sensitive values fully redacted."""
    if not headers:
        return {}
    masked: dict[str, Any] = {}
    for key, value in headers.items():
        if str(key).lower() in _SENSITIVE_KEYS:
            masked[key] = "***"
        else:
            masked[key] = sanitize_for_log(value)
    return masked


def redact_for_log(obj: Any) -> Any:
    """Recursively redact secrets and sanitise strings for DEBUG logging."""
    if isinstance(obj, str):
        return sanitize_for_log(mask_text(obj))
    if isinstance(obj, dict):
        result: dict[Any, Any] = {}
        for key, value in obj.items():
            key_lower = str(key).lower()
            if key_lower in _SENSITIVE_KEYS:
                result[key] = "***" if value is not None else value
            else:
                result[key] = redact_for_log(value)
        return result
    if isinstance(obj, list):
        return [redact_for_log(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(redact_for_log(item) for item in obj)
    return obj


class SanitizeLogFilter(logging.Filter):
    """Logging filter that strips CRLF from rendered records (anti log-forging)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        sanitized = sanitize_for_log(message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True
