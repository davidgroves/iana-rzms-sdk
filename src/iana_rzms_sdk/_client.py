"""Synchronous and asynchronous RZMS API clients.

Security notes:
- Base URLs must be HTTPS (plain HTTP only for localhost; see
  :func:`iana_rzms_sdk._core.resolve_base_url`).
- If you supply your own ``httpx`` client, do not disable TLS verification
  (``verify=False``); the SDK sends a high-value bearer token on every call.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self

import httpx

from iana_rzms_sdk._core import (
    DEFAULT_MAX_RETRIES,
    DEFAULT_TIMEOUT,
    MAX_RESPONSE_BYTES,
    RequestPlan,
    build_url,
    decode_json_body,
    default_sleeper,
    log_request,
    log_response,
    parse_change_requests,
    parse_domain_change_response,
    parse_domains,
    parse_model,
    plan_approve_change_request,
    plan_get_change_request,
    plan_get_domain,
    plan_list_change_requests,
    plan_list_domains,
    plan_preview_domain_update,
    plan_reject_change_request,
    plan_update_domain,
    plan_withdraw_change_request,
    raise_for_api_error,
    resolve_base_url,
    run_with_retries,
    should_retry_status,
    sleep_seconds_for_retry,
)
from iana_rzms_sdk._logging import logger, mask_token, sanitize_for_log
from iana_rzms_sdk.errors import (
    ConfigurationError,
    ResponseParseError,
    TransportError,
    api_error_from_response,
)
from iana_rzms_sdk.models import (
    ChangeRequest,
    ChangeRequestField,
    ChangeRequestStatus,
    Domain,
    DomainUpdate,
    Environment,
)


class _ClientBase:
    def __init__(
        self,
        *,
        token: str,
        environment: Environment | str,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleeper: Callable[[float], None] = default_sleeper,
    ) -> None:
        if not token or not token.strip():
            msg = "token is required"
            raise ConfigurationError(msg)
        self._token = token.strip()
        try:
            self._base_url = resolve_base_url(environment)
        except ValueError as exc:
            raise ConfigurationError(str(exc)) from exc
        self._timeout = timeout
        self._max_retries = max_retries
        self._sleeper = sleeper

    @property
    def base_url(self) -> str:
        return self._base_url

    def _auth_headers(self, *, json_body: bool) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(base_url={self._base_url!r}, token={mask_token(self._token)!r})"
        )


class RzmsClient(_ClientBase):
    """Synchronous RZMS API client."""

    def __init__(
        self,
        *,
        token: str,
        environment: Environment | str,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleeper: Callable[[float], None] = default_sleeper,
        client: httpx.Client | None = None,
    ) -> None:
        super().__init__(
            token=token,
            environment=environment,
            timeout=timeout,
            max_retries=max_retries,
            sleeper=sleeper,
        )
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def list_domains(self) -> list[str]:
        data = self._request(plan_list_domains())
        domains = parse_domains(data)
        logger.info("Listed %s domain(s) from %s", len(domains), self._base_url)
        return domains

    def get_domain(self, domain: str) -> Domain:
        data = self._request(plan_get_domain(domain))
        result = parse_model(Domain, data, context="Domain")
        logger.info("Fetched domain %s", sanitize_for_log(domain))
        return result

    def update_domain(self, domain: str, update: DomainUpdate) -> list[ChangeRequest]:
        data = self._request(plan_update_domain(domain, update))
        requests = parse_domain_change_response(data)
        ticket_ids = [req.id for req in requests if req.id]
        logger.info(
            "Submitted domain update for %s; tickets=%s",
            sanitize_for_log(domain),
            [sanitize_for_log(t) for t in ticket_ids],
        )
        return requests

    def preview_domain_update(self, domain: str, update: DomainUpdate) -> Domain:
        data = self._request(plan_preview_domain_update(domain, update))
        result = parse_model(Domain, data, context="Domain")
        logger.info("Dry-run domain update for %s succeeded", sanitize_for_log(domain))
        return result

    def list_change_requests(
        self,
        status: ChangeRequestStatus | str,
        fields: list[ChangeRequestField | str] | None = None,
    ) -> list[ChangeRequest]:
        data = self._request(plan_list_change_requests(status, fields))
        requests = parse_change_requests(data)
        logger.info("Listed %s change request(s) status=%s", len(requests), status)
        return requests

    def get_change_request(self, request_id: str) -> ChangeRequest:
        data = self._request(plan_get_change_request(request_id))
        result = parse_model(ChangeRequest, data, context="ChangeRequest")
        logger.info("Fetched change request %s", sanitize_for_log(request_id))
        return result

    def approve_change_request(self, request_id: str, comment: str | None = None) -> None:
        self._request(plan_approve_change_request(request_id, comment))
        logger.info("Approved change request %s", sanitize_for_log(request_id))

    def reject_change_request(self, request_id: str, comment: str | None = None) -> None:
        self._request(plan_reject_change_request(request_id, comment))
        logger.info("Rejected change request %s", sanitize_for_log(request_id))

    def withdraw_change_request(self, request_id: str, comment: str | None = None) -> None:
        self._request(plan_withdraw_change_request(request_id, comment))
        logger.info("Withdrew change request %s", sanitize_for_log(request_id))

    def _request(self, plan: RequestPlan) -> Any:
        url = build_url(self._base_url, plan.path)
        headers = self._auth_headers(json_body=plan.json_body is not None)

        def operation() -> tuple[int, Any, dict[str, str]]:
            log_request(
                plan.method,
                url,
                headers,
                params=plan.params,
                payload=plan.json_body,
            )
            try:
                response = self._client.request(
                    plan.method,
                    url,
                    headers=headers,
                    params=plan.params,
                    json=plan.json_body,
                    timeout=self._timeout,
                )
            except httpx.HTTPError as exc:
                msg = f"Transport error calling {plan.method} {url}: {exc}"
                raise TransportError(msg, cause=exc) from exc

            if len(response.content) > MAX_RESPONSE_BYTES:
                msg = (
                    f"Response from {plan.method} {url} exceeds "
                    f"{MAX_RESPONSE_BYTES} bytes; refusing to parse"
                )
                raise ResponseParseError(msg)
            body = decode_json_body(response.text)
            response_headers = {k.lower(): v for k, v in response.headers.items()}
            log_response(url, response.status_code, response_headers, body)
            return response.status_code, body, response_headers

        status_code, body, response_headers = run_with_retries(
            method=plan.method,
            retryable=plan.retryable,
            max_retries=self._max_retries,
            sleeper=self._sleeper,
            operation=operation,
        )
        raise_for_api_error(status_code, body, response_headers)
        return body


class AsyncRzmsClient(_ClientBase):
    """Asynchronous RZMS API client."""

    def __init__(
        self,
        *,
        token: str,
        environment: Environment | str,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        sleeper: Callable[[float], None] = default_sleeper,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            token=token,
            environment=environment,
            timeout=timeout,
            max_retries=max_retries,
            sleeper=sleeper,
        )
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def list_domains(self) -> list[str]:
        data = await self._request(plan_list_domains())
        domains = parse_domains(data)
        logger.info("Listed %s domain(s) from %s", len(domains), self._base_url)
        return domains

    async def get_domain(self, domain: str) -> Domain:
        data = await self._request(plan_get_domain(domain))
        result = parse_model(Domain, data, context="Domain")
        logger.info("Fetched domain %s", sanitize_for_log(domain))
        return result

    async def update_domain(self, domain: str, update: DomainUpdate) -> list[ChangeRequest]:
        data = await self._request(plan_update_domain(domain, update))
        requests = parse_domain_change_response(data)
        ticket_ids = [req.id for req in requests if req.id]
        logger.info(
            "Submitted domain update for %s; tickets=%s",
            sanitize_for_log(domain),
            [sanitize_for_log(t) for t in ticket_ids],
        )
        return requests

    async def preview_domain_update(self, domain: str, update: DomainUpdate) -> Domain:
        data = await self._request(plan_preview_domain_update(domain, update))
        result = parse_model(Domain, data, context="Domain")
        logger.info("Dry-run domain update for %s succeeded", sanitize_for_log(domain))
        return result

    async def list_change_requests(
        self,
        status: ChangeRequestStatus | str,
        fields: list[ChangeRequestField | str] | None = None,
    ) -> list[ChangeRequest]:
        data = await self._request(plan_list_change_requests(status, fields))
        requests = parse_change_requests(data)
        logger.info("Listed %s change request(s) status=%s", len(requests), status)
        return requests

    async def get_change_request(self, request_id: str) -> ChangeRequest:
        data = await self._request(plan_get_change_request(request_id))
        result = parse_model(ChangeRequest, data, context="ChangeRequest")
        logger.info("Fetched change request %s", sanitize_for_log(request_id))
        return result

    async def approve_change_request(self, request_id: str, comment: str | None = None) -> None:
        await self._request(plan_approve_change_request(request_id, comment))
        logger.info("Approved change request %s", sanitize_for_log(request_id))

    async def reject_change_request(self, request_id: str, comment: str | None = None) -> None:
        await self._request(plan_reject_change_request(request_id, comment))
        logger.info("Rejected change request %s", sanitize_for_log(request_id))

    async def withdraw_change_request(self, request_id: str, comment: str | None = None) -> None:
        await self._request(plan_withdraw_change_request(request_id, comment))
        logger.info("Withdrew change request %s", sanitize_for_log(request_id))

    async def _async_sleep(self, delay: float) -> None:
        if self._sleeper is default_sleeper:
            await asyncio.sleep(delay)
        else:
            self._sleeper(delay)

    async def _request(self, plan: RequestPlan) -> Any:
        url = build_url(self._base_url, plan.path)
        headers = self._auth_headers(json_body=plan.json_body is not None)

        # Async retries: implement the same policy without blocking the event
        # loop for sleep via the injected sleeper (tests inject a no-op).
        attempt = 0
        while True:
            attempt += 1
            log_request(
                plan.method,
                url,
                headers,
                params=plan.params,
                payload=plan.json_body,
            )
            try:
                response = await self._client.request(
                    plan.method,
                    url,
                    headers=headers,
                    params=plan.params,
                    json=plan.json_body,
                    timeout=self._timeout,
                )
            except httpx.HTTPError as exc:
                if not plan.retryable or attempt > self._max_retries:
                    msg = f"Transport error calling {plan.method} {url}: {exc}"
                    raise TransportError(msg, cause=exc) from exc

                delay = sleep_seconds_for_retry(attempt, retry_after=None)
                logger.warning(
                    "Transport failure on %s; retry %s/%s in %.1fs",
                    plan.method,
                    attempt,
                    self._max_retries,
                    delay,
                )
                await self._async_sleep(delay)
                continue

            if len(response.content) > MAX_RESPONSE_BYTES:
                msg = (
                    f"Response from {plan.method} {url} exceeds "
                    f"{MAX_RESPONSE_BYTES} bytes; refusing to parse"
                )
                raise ResponseParseError(msg)
            body = decode_json_body(response.text)
            response_headers = {k.lower(): v for k, v in response.headers.items()}
            log_response(url, response.status_code, response_headers, body)

            if (
                plan.retryable
                and should_retry_status(plan.method, response.status_code)
                and attempt <= self._max_retries
            ):
                error = api_error_from_response(
                    status_code=response.status_code,
                    body=body,
                    headers=response_headers,
                )
                delay = sleep_seconds_for_retry(attempt, retry_after=error.retry_after)
                logger.warning(
                    "Retryable status %s on %s; retry %s/%s in %.1fs",
                    response.status_code,
                    plan.method,
                    attempt,
                    self._max_retries,
                    delay,
                )
                await self._async_sleep(delay)
                continue

            raise_for_api_error(response.status_code, body, response_headers)
            return body
