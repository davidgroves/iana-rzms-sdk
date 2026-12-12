from iana_rzms_sdk._logging import mask_headers, mask_text, mask_token, redact_for_log


def test_mask_token_rzms_prefix() -> None:
    masked = mask_token("rzms_abcdefghij")
    assert masked == "***"
    assert "abc" not in masked
    assert "hij" not in masked


def test_mask_token_short() -> None:
    assert mask_token("secret") == "***"


def test_mask_text_bearer_and_token() -> None:
    text = "Authorization: Bearer rzms_abcdefghij and rzms_zzzzzzzzzz"
    masked = mask_text(text)
    assert "rzms_abcdefghij" not in masked
    assert "Bearer" in masked
    assert "***" in masked
    assert "abcdefghij" not in masked


def test_mask_headers() -> None:
    headers = {"Authorization": "Bearer rzms_abcdefghij", "Accept": "application/json"}
    masked = mask_headers(headers)
    assert masked["Accept"] == "application/json"
    assert "rzms_abcdefghij" not in masked["Authorization"]


def test_redact_for_log_nested() -> None:
    payload = {
        "token": "rzms_abcdefghij",
        "nested": {"Authorization": "Bearer rzms_abcdefghij"},
        "items": ["rzms_abcdefghij"],
    }
    redacted = redact_for_log(payload)
    assert "rzms_abcdefghij" not in str(redacted)


def test_mask_text_jwt_and_cookie() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.payload.signature"
    assert jwt not in mask_text(f"token is {jwt}")
    redacted = redact_for_log({"set-cookie": "session=SECRET; HttpOnly", "x": "a\nb"})
    assert "SECRET" not in str(redacted)
    assert redacted["x"] == "a\\nb"
