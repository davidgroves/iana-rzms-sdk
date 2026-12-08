from __future__ import annotations

import httpx
import pytest

from iana_rzms_sdk.errors import AuthenticationError, RateLimitError, TransportError
from iana_rzms_sdk.models import (
    DomainUpdate,
    SigningAlgorithm,
    TrustAnchorChanges,
    TrustAnchorUpdate,
)
from tests.helpers import TEST_BASE, make_response


def test_list_domains(sync_client_factory, sample_domain) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url).endswith("/domains")
        assert request.headers["Authorization"].startswith("Bearer rzms_")
        return make_response(request, body={"domains": ["Example", "test"]})

    client = sync_client_factory(handler)
    assert client.list_domains() == ["example", "test"]
    client.close()


def test_get_domain(sync_client_factory, sample_domain) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/domains/example")
        return make_response(request, body=sample_domain)

    client = sync_client_factory(handler)
    domain = client.get_domain("Example")
    assert domain.name == "example"
    assert domain.trust_anchors is not None
    assert domain.trust_anchors[0].key_tag == 12345
    client.close()


def test_preview_and_update_domain(
    sync_client_factory, sample_domain, sample_change_request
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/update-dry-run"):
            return make_response(request, body=sample_domain)
        return make_response(request, body={"changeRequests": [sample_change_request]})

    update = DomainUpdate(
        trust_anchors=TrustAnchorChanges(
            add=[
                TrustAnchorUpdate(
                    algorithm=SigningAlgorithm.ECDSAP256_SHA256,
                    keyTag=12345,
                    digestType="SHA256",
                    digest="abcdef0123456789",
                )
            ]
        )
    )
    client = sync_client_factory(handler)
    preview = client.preview_domain_update("example", update)
    created = client.update_domain("example", update)
    assert preview.name == "example"
    assert created[0].id == "RAA1234567"
    assert any(path.endswith("/update-dry-run") for path in calls)
    assert any(path.endswith("/update") for path in calls)
    client.close()


def test_change_request_actions(sync_client_factory, sample_change_request) -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/requests"):
            assert request.url.params.get("status") == "OPEN"
            return make_response(request, body={"requests": [sample_change_request]})
        if request.method == "GET":
            return make_response(request, body=sample_change_request)
        return make_response(request, body={})

    client = sync_client_factory(handler)
    listed = client.list_change_requests("OPEN", fields=["DOMAIN"])
    assert listed[0].id == "RAA1234567"
    assert client.get_change_request("RAA1234567").domain == "example"
    client.approve_change_request("RAA1234567", comment="ok")
    client.reject_change_request("RAA1234567", comment="no")
    client.withdraw_change_request("RAA1234567")
    assert any(path.endswith("/approve") for _, path in seen)
    assert any(path.endswith("/reject") for _, path in seen)
    assert any(path.endswith("/withdraw") for _, path in seen)
    client.close()


def test_auth_error_is_critical_path(sync_client_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(
            request,
            status=401,
            body={
                "title": "Unauthorized",
                "status": 401,
                "detail": "bad token",
                "traceId": "t1",
            },
        )

    client = sync_client_factory(handler)
    with pytest.raises(AuthenticationError) as excinfo:
        client.list_domains()
    assert excinfo.value.trace_id == "t1"
    client.close()


def test_get_retries_on_429(sync_client_factory) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return make_response(
                request,
                status=429,
                body={"title": "Rate limit exceeded", "status": 429},
                headers={"Retry-After": "0"},
            )
        return make_response(request, body={"domains": ["example"]})

    client = sync_client_factory(handler)
    assert client.list_domains() == ["example"]
    assert attempts["count"] == 3
    client.close()


def test_post_does_not_retry(sync_client_factory) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return make_response(
            request,
            status=429,
            body={"title": "Rate limit exceeded", "status": 429},
            headers={"Retry-After": "0"},
        )

    client = sync_client_factory(handler)
    update = DomainUpdate()
    with pytest.raises(RateLimitError):
        client.update_domain("example", update)
    assert attempts["count"] == 1
    client.close()


def test_transport_error(sync_client_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        msg = "boom"
        raise httpx.ConnectError(msg, request=request)

    client = sync_client_factory(handler)
    with pytest.raises(TransportError):
        client.list_domains()
    client.close()


def test_repr_hides_token(sync_client_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(request, body={"domains": []})

    client = sync_client_factory(handler)
    rendered = repr(client)
    assert "rzms_testtoken1234567890" not in rendered
    assert TEST_BASE in rendered
    client.close()


def test_context_manager(sync_client_factory) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(request, body={"domains": ["x"]})

    client = sync_client_factory(handler)
    with client as opened:
        assert opened.list_domains() == ["x"]
