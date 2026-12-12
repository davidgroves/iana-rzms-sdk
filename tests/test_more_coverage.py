"""Extra branch coverage for edge cases."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from iana_rzms_sdk._core import (
    decode_json_body,
    parse_model,
    raise_for_api_error,
    serialize_comment,
)
from iana_rzms_sdk._logging import mask_headers, mask_token
from iana_rzms_sdk.dnssec import DsRecordError, format_trust_anchor, parse_ds_record
from iana_rzms_sdk.errors import (
    ApiError,
    ResponseParseError,
    ServerError,
    api_error_from_response,
)
from iana_rzms_sdk.models import Domain, TrustAnchor
from tests.helpers import make_response


def test_mask_token_variants() -> None:
    assert mask_token("") == "***"
    assert mask_token("longtokenvalue") == "***"
    assert mask_headers(None) == {}


def test_decode_json_and_comment() -> None:
    assert decode_json_body("") is None
    assert decode_json_body("not-json") == "not-json"
    assert serialize_comment(None) == {}
    assert serialize_comment("hi") == {"comment": "hi"}


def test_parse_model_failure() -> None:
    with pytest.raises(ResponseParseError):
        parse_model(Domain, {"name": {"nested": True}}, context="Domain")


def test_server_error_and_plain_message() -> None:
    error = api_error_from_response(
        status_code=500,
        body={"message": "boom"},
    )
    assert isinstance(error, ServerError)
    assert error.detail == "boom"

    generic = api_error_from_response(status_code=418, body="teapot")
    assert isinstance(generic, ApiError)
    assert generic.status_code == 418


def test_raise_for_success_is_noop() -> None:
    raise_for_api_error(200, {"ok": True}, {})


def test_format_trust_anchor_missing_fields() -> None:
    assert format_trust_anchor(TrustAnchor()) == "   "


def test_parse_ds_non_int_alg() -> None:
    with pytest.raises(DsRecordError, match="Invalid algorithm"):
        parse_ds_record("1 x 2 deadbeef")


@pytest.mark.asyncio
async def test_async_transport_retry(
    async_client_factory,
) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise httpx.ConnectError("temp", request=request)
        return make_response(request, body={"domains": ["example"]})

    client = async_client_factory(handler)
    async with client:
        assert await client.list_domains() == ["example"]
    assert attempts["count"] == 2


def test_exit_code_apierror_branches() -> None:
    from iana_rzms_sdk import cli
    from iana_rzms_sdk.errors import ApiError, ConfigurationError, RzmsError

    assert cli.exit_code_for_error(ConfigurationError("x")) == cli.EXIT_USAGE
    assert cli.exit_code_for_error(ApiError("x", status_code=401)) == cli.EXIT_AUTH
    assert cli.exit_code_for_error(ApiError("x", status_code=400)) == cli.EXIT_CLIENT
    assert cli.exit_code_for_error(ApiError("x", status_code=503)) == cli.EXIT_TRANSIENT
    assert cli.exit_code_for_error(ApiError("x", status_code=418)) == cli.EXIT_CLIENT
    assert cli.exit_code_for_error(RzmsError("x")) == cli.EXIT_CLIENT


def test_cli_missing_update_file(tmp_path: Path) -> None:
    from iana_rzms_sdk import cli
    from tests.helpers import TEST_TOKEN

    missing = tmp_path / "nope.json"
    code = cli.main(
        [
            "--token",
            TEST_TOKEN,
            "--environment",
            "ote",
            "domains",
            "update",
            "example",
            "--file",
            str(missing),
        ]
    )
    assert code == cli.EXIT_USAGE


def test_invalid_retry_after_and_span_fields() -> None:
    error = api_error_from_response(
        status_code=429,
        body={
            "title": "Rate limit exceeded",
            "status": 429,
            "trace_id": "abc",
            "span_id": "def",
            "errors": [{"message": "slow", "parameter": "status"}],
        },
        headers={"Retry-After": "soon"},
    )
    assert error.retry_after is None
    assert error.trace_id == "abc"
    assert error.errors[0]["parameter"] == "status"


def test_client_invalid_environment() -> None:
    from iana_rzms_sdk import RzmsClient
    from iana_rzms_sdk.errors import ConfigurationError

    with pytest.raises(ConfigurationError):
        RzmsClient(token="rzms_abc", environment="not-valid")


def test_retry_after_capped() -> None:
    from iana_rzms_sdk._core import MAX_RETRY_DELAY, sleep_seconds_for_retry

    assert sleep_seconds_for_retry(1, retry_after=999999.0) == MAX_RETRY_DELAY


def test_http_base_url_rejected_except_localhost() -> None:
    from iana_rzms_sdk._core import resolve_base_url

    with pytest.raises(ValueError, match="https"):
        resolve_base_url("http://evil.example/v1")
    assert resolve_base_url("http://localhost:8000/v1") == "http://localhost:8000/v1"
    assert resolve_base_url("http://127.0.0.1:8000/v1") == "http://127.0.0.1:8000/v1"
