from iana_rzms_sdk._logging import mask_headers, mask_text, mask_token, redact_for_log


def test_mask_token_rzms_prefix() -> None:
    assert mask_token("rzms_abcdefghij") == "rzms_abc****hij"


def test_mask_token_short() -> None:
    assert mask_token("secret") == "***"


def test_mask_text_bearer_and_token() -> None:
    text = "Authorization: Bearer rzms_abcdefghij and rzms_zzzzzzzzzz"
    masked = mask_text(text)
    assert "rzms_abcdefghij" not in masked
    assert "Bearer" in masked
    assert "****" in masked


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
