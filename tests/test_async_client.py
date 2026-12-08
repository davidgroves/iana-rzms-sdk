from __future__ import annotations

import httpx
import pytest

from iana_rzms_sdk.models import DomainUpdate
from tests.helpers import make_response


@pytest.mark.asyncio
async def test_async_list_and_get(async_client_factory, sample_domain) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/domains"):
            return make_response(request, body={"domains": ["example"]})
        return make_response(request, body=sample_domain)

    client = async_client_factory(handler)
    async with client:
        assert await client.list_domains() == ["example"]
        domain = await client.get_domain("example")
        assert domain.name == "example"


@pytest.mark.asyncio
async def test_async_mutations(async_client_factory, sample_domain, sample_change_request) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/update-dry-run"):
            return make_response(request, body=sample_domain)
        if request.url.path.endswith("/update"):
            return make_response(request, body={"changeRequests": [sample_change_request]})
        if request.method == "GET" and request.url.path.endswith("/requests"):
            return make_response(request, body={"requests": [sample_change_request]})
        if request.method == "GET":
            return make_response(request, body=sample_change_request)
        return make_response(request, body={})

    client = async_client_factory(handler)
    update = DomainUpdate()
    async with client:
        preview = await client.preview_domain_update("example", update)
        created = await client.update_domain("example", update)
        listed = await client.list_change_requests("OPEN")
        fetched = await client.get_change_request("RAA1234567")
        await client.approve_change_request("RAA1234567")
        await client.reject_change_request("RAA1234567")
        await client.withdraw_change_request("RAA1234567")
    assert preview.name == "example"
    assert created[0].id == "RAA1234567"
    assert listed[0].id == "RAA1234567"
    assert fetched.id == "RAA1234567"


@pytest.mark.asyncio
async def test_async_retries_get(async_client_factory) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return make_response(
                request,
                status=503,
                body={"title": "Unavailable", "status": 503},
            )
        return make_response(request, body={"domains": ["example"]})

    client = async_client_factory(handler)
    async with client:
        assert await client.list_domains() == ["example"]
    assert attempts["count"] == 2
