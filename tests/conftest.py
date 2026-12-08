"""Shared pytest fixtures."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest

from iana_rzms_sdk._client import AsyncRzmsClient, RzmsClient
from iana_rzms_sdk._logging import LOGGER_NAME
from iana_rzms_sdk.models import Environment
from tests.helpers import TEST_BASE, TEST_TOKEN


@pytest.fixture(autouse=True)
def reset_logger() -> Iterator[None]:
    logger = logging.getLogger(LOGGER_NAME)
    original_handlers = list(logger.handlers)
    original_level = logger.level
    original_propagate = logger.propagate
    yield
    for handler in list(logger.handlers):
        if handler not in original_handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(original_level)
    logger.propagate = original_propagate


@pytest.fixture
def noop_sleeper() -> Callable[[float], None]:
    return lambda _seconds: None


@pytest.fixture
def sync_client_factory(
    noop_sleeper: Callable[[float], None],
) -> Callable[[Callable[[httpx.Request], httpx.Response]], RzmsClient]:
    def factory(handler: Callable[[httpx.Request], httpx.Response]) -> RzmsClient:
        transport = httpx.MockTransport(handler)
        http_client = httpx.Client(transport=transport, base_url=TEST_BASE)
        return RzmsClient(
            token=TEST_TOKEN,
            environment=TEST_BASE,
            client=http_client,
            sleeper=noop_sleeper,
            max_retries=2,
        )

    return factory


@pytest.fixture
def async_client_factory(
    noop_sleeper: Callable[[float], None],
) -> Callable[[Callable[[httpx.Request], httpx.Response]], AsyncRzmsClient]:
    def factory(handler: Callable[[httpx.Request], httpx.Response]) -> AsyncRzmsClient:
        transport = httpx.MockTransport(handler)
        http_client = httpx.AsyncClient(transport=transport, base_url=TEST_BASE)
        return AsyncRzmsClient(
            token=TEST_TOKEN,
            environment=TEST_BASE,
            client=http_client,
            sleeper=noop_sleeper,
            max_retries=2,
        )

    return factory


@pytest.fixture
def sample_domain() -> dict[str, Any]:
    return {
        "name": "example",
        "trustAnchors": [
            {
                "algorithm": "ECDSAP256_SHA256",
                "keyTag": 12345,
                "digestType": "SHA256",
                "digest": "abcdef0123456789",
            }
        ],
        "nameServers": [{"hostname": "ns1.example.net", "ipAddresses": ["192.0.2.1"]}],
    }


@pytest.fixture
def sample_change_request() -> dict[str, Any]:
    return {
        "id": "RAA1234567",
        "domain": "example",
        "status": "OPEN",
        "clientRequestId": "client-1",
        "changes": [{"field": "trustAnchors", "description": ["add DS"]}],
    }


@pytest.fixture
def ote_environment() -> Environment:
    return Environment.OTE
