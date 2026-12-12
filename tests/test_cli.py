from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from iana_rzms_sdk import cli
from iana_rzms_sdk.errors import AuthenticationError, NotFoundError, RateLimitError
from tests.helpers import TEST_TOKEN, make_response


@pytest.fixture
def mock_http(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"handler": None}

    real_client = httpx.Client

    def factory(*args: Any, **kwargs: Any) -> httpx.Client:
        assert state["handler"] is not None
        kwargs = dict(kwargs)
        kwargs["transport"] = httpx.MockTransport(state["handler"])
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", factory)
    return state


def test_cli_domains_list_json(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(request, body={"domains": ["example"]})

    mock_http["handler"] = handler
    monkeypatch.setenv("RZMS_TOKEN", TEST_TOKEN)
    code = cli.main(["--environment", "ote", "domains", "list"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == {"domains": ["example"]}


def test_cli_domains_update_dry_run_default(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sample_domain: dict[str, Any],
) -> None:
    update_file = tmp_path / "update.json"
    update_file.write_text("{}", encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/update-dry-run")
        return make_response(request, body=sample_domain)

    mock_http["handler"] = handler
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
            str(update_file),
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["name"] == "example"


def test_cli_domains_update_submit(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    sample_change_request: dict[str, Any],
) -> None:
    update_file = tmp_path / "update.json"
    update_file.write_text("{}", encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/update")
        return make_response(request, body={"changeRequests": [sample_change_request]})

    mock_http["handler"] = handler
    code = cli.main(
        [
            "--token",
            TEST_TOKEN,
            "--base-url",
            "https://rzm.test.example/v1",
            "domains",
            "update",
            "example",
            "--file",
            str(update_file),
            "--submit",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["changeRequests"][0]["id"] == "RAA1234567"


def test_cli_requests_flow(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    sample_change_request: dict[str, Any],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/requests"):
            return make_response(request, body={"requests": [sample_change_request]})
        if request.method == "GET":
            return make_response(request, body=sample_change_request)
        return make_response(request, body={})

    mock_http["handler"] = handler
    assert (
        cli.main(
            [
                "--token",
                TEST_TOKEN,
                "--environment",
                "production",
                "requests",
                "list",
                "--status",
                "OPEN",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "--token",
                TEST_TOKEN,
                "--environment",
                "production",
                "requests",
                "get",
                "RAA1234567",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "--token",
                TEST_TOKEN,
                "--environment",
                "production",
                "requests",
                "approve",
                "RAA1234567",
                "--comment",
                "ok",
                "--submit",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "RAA1234567" in out


def test_cli_missing_token_is_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RZMS_TOKEN", raising=False)
    code = cli.main(["--environment", "ote", "domains", "list"])
    assert code == cli.EXIT_USAGE


def test_cli_auth_failure_exit_code(mock_http: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(
            request,
            status=401,
            body={"title": "Unauthorized", "status": 401, "detail": "bad"},
        )

    mock_http["handler"] = handler
    code = cli.main(["--token", TEST_TOKEN, "--environment", "ote", "domains", "list"])
    assert code == cli.EXIT_AUTH


def test_exit_code_mapping() -> None:
    assert cli.exit_code_for_error(AuthenticationError("x", status_code=401)) == cli.EXIT_AUTH
    assert cli.exit_code_for_error(NotFoundError("x", status_code=404)) == cli.EXIT_CLIENT
    assert cli.exit_code_for_error(RateLimitError("x", status_code=429)) == cli.EXIT_TRANSIENT
    assert cli.exit_code_for_error(RuntimeError("boom")) == cli.EXIT_INTERNAL


def test_cli_invalid_update_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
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
            str(bad),
        ]
    )
    assert code == cli.EXIT_USAGE


def test_cli_requests_reject_and_withdraw(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(request, body={})

    mock_http["handler"] = handler
    assert (
        cli.main(
            [
                "--token",
                TEST_TOKEN,
                "--environment",
                "ote",
                "requests",
                "reject",
                "RAA1234567",
                "--comment",
                "no",
                "--submit",
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "--token",
                TEST_TOKEN,
                "--environment",
                "ote",
                "requests",
                "withdraw",
                "RAA1234567",
                "--submit",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "reject" in out
    assert "withdraw" in out


def test_cli_domains_get(
    mock_http: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    sample_domain: dict[str, Any],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(request, body=sample_domain)

    mock_http["handler"] = handler
    code = cli.main(["--token", TEST_TOKEN, "--environment", "ote", "domains", "get", "example"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["name"] == "example"


def test_cli_not_found_exit_code(mock_http: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(
            request,
            status=404,
            body={"title": "Not Found", "status": 404, "detail": "missing"},
        )

    mock_http["handler"] = handler
    code = cli.main(["--token", TEST_TOKEN, "--environment", "ote", "domains", "get", "missing"])
    assert code == cli.EXIT_CLIENT


def test_cli_rate_limit_exit_code(
    mock_http: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("iana_rzms_sdk._core.time.sleep", lambda _seconds: None)

    def handler(request: httpx.Request) -> httpx.Response:
        return make_response(
            request,
            status=429,
            body={"title": "Rate limit exceeded", "status": 429},
            headers={"Retry-After": "0"},
        )

    mock_http["handler"] = handler
    code = cli.main(["--token", TEST_TOKEN, "--environment", "ote", "domains", "list"])
    assert code == cli.EXIT_TRANSIENT


def test_cli_missing_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RZMS_ENVIRONMENT", raising=False)
    code = cli.main(["--token", TEST_TOKEN, "domains", "list"])
    assert code == cli.EXIT_USAGE


def test_cli_invalid_update_schema(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"notAField": 1}', encoding="utf-8")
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
            str(bad),
        ]
    )
    assert code == cli.EXIT_USAGE


def test_cli_help_exits_zero() -> None:
    assert cli.main(["--help"]) == 0


def test_cli_mutation_requires_submit(mock_http: dict[str, Any]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("must not be called without --submit")

    mock_http["handler"] = handler
    code = cli.main(
        ["--token", TEST_TOKEN, "--environment", "ote", "requests", "approve", "RAA1234567"]
    )
    assert code == cli.EXIT_USAGE
