"""I/O-free request building, response parsing, and retry policy."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from typing import Any, TypeVar
from urllib.parse import quote, urlsplit

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from iana_rzms_sdk._logging import logger, mask_headers, redact_for_log, sanitize_for_log
from iana_rzms_sdk.errors import (
    ApiError,
    ResponseParseError,
    TransportError,
    api_error_from_response,
)
from iana_rzms_sdk.models import (
    ChangeRequest,
    ChangeRequestField,
    ChangeRequestsResponse,
    ChangeRequestStatus,
    Comment,
    DomainChangeResponse,
    DomainsResponse,
    DomainUpdate,
    Environment,
)

T = TypeVar("T", bound=BaseModel)

DEFAULT_TIMEOUT = 60.0
DEFAULT_MAX_RETRIES = 3
MAX_RETRY_DELAY = 60.0
MAX_RESPONSE_BYTES = 10_000_000
RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def resolve_base_url(environment: Environment | str) -> str:
    """Resolve an environment enum or custom base URL string.

    HTTPS is required. Plain HTTP is accepted only for localhost test
    doubles, so bearer tokens are never sent in cleartext to a remote host.
    """
    if isinstance(environment, Environment):
        return environment.base_url.rstrip("/")
    value = environment.strip().rstrip("/")
    if value.lower() in {"ote", "production"}:
        return Environment(value.lower()).base_url.rstrip("/")
    parts = urlsplit(value)
    if parts.scheme == "https" and parts.netloc:
        return value
    if parts.scheme == "http" and (parts.hostname or "") in _LOCAL_HTTP_HOSTS:
        return value
    msg = (
        "environment must be Environment.OTE, Environment.PRODUCTION, "
        "'ote', 'production', or an absolute https:// base URL ending in /v1 "
        "(http:// is allowed only for localhost)"
    )
    raise ValueError(msg)


def build_url(base_url: str, path: str) -> str:
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{base_url.rstrip('/')}{path}"


def encode_domain(domain: str) -> str:
    return quote(domain.strip().lower(), safe="")


def encode_request_id(request_id: str) -> str:
    return quote(request_id.strip(), safe="")


def serialize_comment(comment: str | None) -> dict[str, Any]:
    body = Comment(comment=comment)
    data = body.model_dump(by_alias=True, exclude_none=True, mode="json")
    return data if data else {}


def parse_model(model_type: type[T], data: Any, *, context: str) -> T:
    try:
        return model_type.model_validate(data)
    except PydanticValidationError as exc:
        msg = f"Failed to parse {context}: {exc}"
        raise ResponseParseError(msg, body=data) from exc


def parse_domains(data: Any) -> list[str]:
    if isinstance(data, list):
        logger.warning(
            "list_domains received a bare array; the current OpenAPI spec wraps "
            "domains in an object. Continuing with the array payload."
        )
        return [str(item).strip().lower() for item in data]
    parsed = parse_model(DomainsResponse, data, context="DomainsResponse")
    return [name.strip().lower() for name in parsed.domains]


def parse_change_requests(data: Any) -> list[ChangeRequest]:
    if isinstance(data, list):
        logger.warning(
            "list_change_requests received a bare array; the current OpenAPI "
            "spec wraps requests in an object. Continuing with the array payload."
        )
        return [parse_model(ChangeRequest, item, context="ChangeRequest") for item in data]
    parsed = parse_model(ChangeRequestsResponse, data, context="ChangeRequestsResponse")
    return list(parsed.requests)


def parse_domain_change_response(data: Any) -> list[ChangeRequest]:
    parsed = parse_model(DomainChangeResponse, data, context="DomainChangeResponse")
    return list(parsed.change_requests or [])


def list_change_requests_params(
    status: ChangeRequestStatus | str,
    fields: list[ChangeRequestField | str] | None,
) -> dict[str, Any]:
    status_value = status.value if isinstance(status, ChangeRequestStatus) else str(status)
    params: dict[str, Any] = {"status": status_value}
    if fields:
        params["fields"] = [
            field.value if isinstance(field, ChangeRequestField) else str(field) for field in fields
        ]
    return params


def sleep_seconds_for_retry(
    attempt: int,
    *,
    retry_after: float | None,
    base_delay: float = 1.0,
) -> float:
    if retry_after is not None and retry_after >= 0:
        return min(retry_after, MAX_RETRY_DELAY)
    return min(base_delay * (2 ** (attempt - 1)), MAX_RETRY_DELAY)


def should_retry_status(method: str, status_code: int) -> bool:
    if method.upper() != "GET":
        return False
    return status_code in RETRYABLE_STATUS_CODES


class RequestPlan:
    """Description of a single HTTP call before I/O."""

    def __init__(
        self,
        *,
        method: str,
        path: str,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
        retryable: bool = False,
    ) -> None:
        self.method = method.upper()
        self.path = path
        self.params = dict(params) if params else None
        self.json_body = dict(json_body) if json_body else None
        self.retryable = retryable


def plan_list_domains() -> RequestPlan:
    return RequestPlan(method="GET", path="/domains", retryable=True)


def plan_get_domain(domain: str) -> RequestPlan:
    return RequestPlan(
        method="GET",
        path=f"/domains/{encode_domain(domain)}",
        retryable=True,
    )


def plan_update_domain(domain: str, update: DomainUpdate) -> RequestPlan:
    return RequestPlan(
        method="POST",
        path=f"/domains/{encode_domain(domain)}/update",
        json_body=update.to_api_dict(),
        retryable=False,
    )


def plan_preview_domain_update(domain: str, update: DomainUpdate) -> RequestPlan:
    return RequestPlan(
        method="POST",
        path=f"/domains/{encode_domain(domain)}/update-dry-run",
        json_body=update.to_api_dict(),
        retryable=False,
    )


def plan_list_change_requests(
    status: ChangeRequestStatus | str,
    fields: list[ChangeRequestField | str] | None = None,
) -> RequestPlan:
    return RequestPlan(
        method="GET",
        path="/requests",
        params=list_change_requests_params(status, fields),
        retryable=True,
    )


def plan_get_change_request(request_id: str) -> RequestPlan:
    return RequestPlan(
        method="GET",
        path=f"/requests/{encode_request_id(request_id)}",
        retryable=True,
    )


def plan_approve_change_request(request_id: str, comment: str | None) -> RequestPlan:
    return RequestPlan(
        method="POST",
        path=f"/requests/{encode_request_id(request_id)}/approve",
        json_body=serialize_comment(comment),
        retryable=False,
    )


def plan_reject_change_request(request_id: str, comment: str | None) -> RequestPlan:
    return RequestPlan(
        method="POST",
        path=f"/requests/{encode_request_id(request_id)}/reject",
        json_body=serialize_comment(comment),
        retryable=False,
    )


def plan_withdraw_change_request(request_id: str, comment: str | None) -> RequestPlan:
    return RequestPlan(
        method="POST",
        path=f"/requests/{encode_request_id(request_id)}/withdraw",
        json_body=serialize_comment(comment),
        retryable=False,
    )


def log_request(
    method: str,
    url: str,
    headers: Mapping[str, Any],
    *,
    params: Any = None,
    payload: Any = None,
) -> None:
    logger.debug(
        "REQUEST %s %s headers=%s params=%s payload=%s",
        method,
        url,
        redact_for_log(mask_headers(dict(headers))),
        redact_for_log(params),
        redact_for_log(payload),
    )


def log_response(url: str, status_code: int, headers: Mapping[str, Any], body: Any) -> None:
    logger.debug(
        "RESPONSE %s status=%s headers=%s body=%s",
        url,
        status_code,
        redact_for_log(mask_headers(dict(headers))),
        redact_for_log(body),
    )


def decode_json_body(text: str) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def raise_for_api_error(status_code: int, body: Any, headers: Mapping[str, str]) -> None:
    if 200 <= status_code < 300:
        return
    error = api_error_from_response(
        status_code=status_code,
        body=body,
        headers=dict(headers),
    )
    if isinstance(error, ApiError) and error.status_code in {401, 403, 426}:
        logger.critical(
            "Authentication/authorization failure status=%s title=%s detail=%s trace_id=%s",
            error.status_code,
            sanitize_for_log(error.title or ""),
            sanitize_for_log(error.detail or ""),
            sanitize_for_log(error.trace_id or ""),
        )
    else:
        logger.warning(
            "API error status=%s title=%s detail=%s trace_id=%s",
            error.status_code,
            sanitize_for_log(error.title or ""),
            sanitize_for_log(error.detail or ""),
            sanitize_for_log(error.trace_id or ""),
        )
    raise error


def run_with_retries(
    *,
    method: str,
    retryable: bool,
    max_retries: int,
    sleeper: Callable[[float], None],
    operation: Callable[[], tuple[int, Any, dict[str, str]]],
) -> tuple[int, Any, dict[str, str]]:
    """Execute an operation with GET-only retries for transient failures."""
    attempt = 0
    while True:
        attempt += 1
        try:
            status_code, body, headers = operation()
        except TransportError:
            if not retryable or attempt > max_retries:
                raise
            delay = sleep_seconds_for_retry(attempt, retry_after=None)
            logger.warning(
                "Transport failure on %s; retry %s/%s in %.1fs",
                method,
                attempt,
                max_retries,
                delay,
            )
            sleeper(delay)
            continue

        if retryable and should_retry_status(method, status_code) and attempt <= max_retries:
            error = api_error_from_response(
                status_code=status_code,
                body=body,
                headers=headers,
            )
            delay = sleep_seconds_for_retry(attempt, retry_after=error.retry_after)
            logger.warning(
                "Retryable status %s on %s; retry %s/%s in %.1fs",
                status_code,
                method,
                attempt,
                max_retries,
                delay,
            )
            sleeper(delay)
            continue

        return status_code, body, headers


def default_sleeper(seconds: float) -> None:
    time.sleep(seconds)


# Re-export Domain for typing convenience in client modules.
__all__ = [
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_TIMEOUT",
    "RequestPlan",
    "build_url",
    "decode_json_body",
    "default_sleeper",
    "log_request",
    "log_response",
    "parse_change_requests",
    "parse_domain_change_response",
    "parse_domains",
    "parse_model",
    "plan_approve_change_request",
    "plan_get_change_request",
    "plan_get_domain",
    "plan_list_change_requests",
    "plan_list_domains",
    "plan_preview_domain_update",
    "plan_reject_change_request",
    "plan_update_domain",
    "plan_withdraw_change_request",
    "raise_for_api_error",
    "resolve_base_url",
    "run_with_retries",
    "serialize_comment",
]
