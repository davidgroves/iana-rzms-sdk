"""Exception hierarchy for the RZMS SDK."""

from __future__ import annotations

from typing import Any


class RzmsError(Exception):
    """Base error for all RZMS SDK failures."""


class ConfigurationError(RzmsError):
    """Raised when client configuration is invalid or incomplete."""


class TransportError(RzmsError):
    """Raised when the HTTP transport fails (connection, timeout, etc.)."""

    def __init__(self, message: str, *, cause: BaseException | None = None) -> None:
        super().__init__(message)
        self.cause = cause


class ResponseParseError(RzmsError):
    """Raised when a success response body cannot be parsed into a model."""

    def __init__(self, message: str, *, body: Any = None) -> None:
        super().__init__(message)
        self.body = body


class ApiError(RzmsError):
    """Raised for non-success HTTP responses from the RZMS API."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        title: str | None = None,
        detail: str | None = None,
        problem_type: str | None = None,
        instance: str | None = None,
        trace_id: str | None = None,
        span_id: str | None = None,
        errors: list[dict[str, str]] | None = None,
        retry_after: float | None = None,
        body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.title = title
        self.detail = detail
        self.problem_type = problem_type
        self.instance = instance
        self.trace_id = trace_id
        self.span_id = span_id
        self.errors = errors or []
        self.retry_after = retry_after
        self.body = body
        self.headers = headers or {}


class BadRequestError(ApiError):
    """HTTP 400."""


class AuthenticationError(ApiError):
    """HTTP 401 — missing or invalid authentication token."""


class ForbiddenError(ApiError):
    """HTTP 403 — authenticated but not permitted."""


class NotFoundError(ApiError):
    """HTTP 404."""


class ConflictError(ApiError):
    """HTTP 409."""


class ValidationError(ApiError):
    """HTTP 422 — request failed validation."""


class UpgradeRequiredError(ApiError):
    """HTTP 426 — authentication token requires refresh."""


class RateLimitError(ApiError):
    """HTTP 429."""


class ServerError(ApiError):
    """HTTP 5xx."""


_STATUS_MAP: dict[int, type[ApiError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    422: ValidationError,
    426: UpgradeRequiredError,
    429: RateLimitError,
}


def api_error_from_response(
    *,
    status_code: int,
    body: Any,
    headers: dict[str, str] | None = None,
) -> ApiError:
    """Build a typed ApiError subclass from an HTTP response."""
    headers = headers or {}
    title: str | None = None
    detail: str | None = None
    type_: str | None = None
    instance: str | None = None
    trace_id: str | None = None
    span_id: str | None = None
    field_errors: list[dict[str, str]] = []

    if isinstance(body, dict):
        title = _as_optional_str(body.get("title"))
        detail = _as_optional_str(body.get("detail") or body.get("message"))
        type_ = _as_optional_str(body.get("type"))
        instance = _as_optional_str(body.get("instance"))
        trace_id = _as_optional_str(body.get("traceId") or body.get("trace_id"))
        span_id = _as_optional_str(body.get("spanId") or body.get("span_id"))
        raw_errors = body.get("errors")
        if isinstance(raw_errors, list):
            for item in raw_errors:
                if isinstance(item, dict) and "message" in item:
                    entry: dict[str, str] = {"message": str(item["message"])}
                    if item.get("field") is not None:
                        entry["field"] = str(item["field"])
                    if item.get("parameter") is not None:
                        entry["parameter"] = str(item["parameter"])
                    field_errors.append(entry)

    retry_after = _parse_retry_after(headers.get("retry-after") or headers.get("Retry-After"))
    message_parts = [f"HTTP {status_code}"]
    if title:
        message_parts.append(title)
    if detail:
        message_parts.append(detail)
    message = ": ".join(message_parts)

    cls = _STATUS_MAP.get(status_code)
    if cls is None and status_code >= 500:
        cls = ServerError
    if cls is None:
        cls = ApiError

    return cls(
        message,
        status_code=status_code,
        title=title,
        detail=detail,
        problem_type=type_,
        instance=instance,
        trace_id=trace_id,
        span_id=span_id,
        errors=field_errors,
        retry_after=retry_after,
        body=body,
        headers=headers,
    )


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _parse_retry_after(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None
