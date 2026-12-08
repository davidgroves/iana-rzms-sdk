from iana_rzms_sdk.errors import (
    AuthenticationError,
    RateLimitError,
    UpgradeRequiredError,
    ValidationError,
    api_error_from_response,
)


def test_api_error_from_problem_details() -> None:
    error = api_error_from_response(
        status_code=401,
        body={
            "type": "about:blank",
            "title": "Unauthorized",
            "status": 401,
            "detail": "Invalid request",
            "traceId": "abc",
            "spanId": "def",
        },
        headers={},
    )
    assert isinstance(error, AuthenticationError)
    assert error.trace_id == "abc"
    assert error.detail == "Invalid request"


def test_validation_error_field_list() -> None:
    error = api_error_from_response(
        status_code=422,
        body={
            "title": "Unprocessable Content",
            "status": 422,
            "detail": "Validation failure",
            "errors": [{"field": "title", "message": "must not be null"}],
        },
    )
    assert isinstance(error, ValidationError)
    assert error.errors[0]["field"] == "title"


def test_rate_limit_retry_after() -> None:
    error = api_error_from_response(
        status_code=429,
        body={"title": "Rate limit exceeded", "status": 429},
        headers={"Retry-After": "2.5"},
    )
    assert isinstance(error, RateLimitError)
    assert error.retry_after == 2.5


def test_upgrade_required() -> None:
    error = api_error_from_response(
        status_code=426,
        body={"title": "Upgrade Required", "status": 426, "detail": "refresh"},
    )
    assert isinstance(error, UpgradeRequiredError)
