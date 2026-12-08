import pytest

from iana_rzms_sdk._client import RzmsClient
from iana_rzms_sdk._core import (
    parse_change_requests,
    parse_domains,
    resolve_base_url,
    should_retry_status,
    sleep_seconds_for_retry,
)
from iana_rzms_sdk.errors import ConfigurationError
from iana_rzms_sdk.models import Environment


def test_resolve_base_url() -> None:
    assert resolve_base_url(Environment.OTE) == "https://rzm-ote.iana.org/v1"
    assert resolve_base_url("production") == "https://rzm.iana.org/v1"
    assert resolve_base_url("https://example.test/v1/") == "https://example.test/v1"


def test_resolve_base_url_rejects_relative() -> None:
    with pytest.raises(ValueError, match="absolute http"):
        resolve_base_url("not-a-url")


def test_parse_domains_wrapped_and_bare() -> None:
    assert parse_domains({"domains": ["Example", "TEST"]}) == ["example", "test"]
    assert parse_domains(["A", "b"]) == ["a", "b"]


def test_parse_change_requests_wrapped_and_bare() -> None:
    wrapped = parse_change_requests({"requests": [{"id": "R1", "domain": "example"}]})
    assert wrapped[0].id == "R1"
    bare = parse_change_requests([{"id": "R2"}])
    assert bare[0].id == "R2"


def test_retry_policy() -> None:
    assert should_retry_status("GET", 429)
    assert not should_retry_status("POST", 429)
    assert sleep_seconds_for_retry(1, retry_after=None) == 1.0
    assert sleep_seconds_for_retry(3, retry_after=None) == 4.0
    assert sleep_seconds_for_retry(1, retry_after=2.5) == 2.5


def test_client_requires_token() -> None:
    with pytest.raises(ConfigurationError):
        RzmsClient(token="", environment=Environment.OTE)
