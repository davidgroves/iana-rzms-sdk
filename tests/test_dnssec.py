import pytest

from iana_rzms_sdk.dnssec import DsRecordError, format_trust_anchor, parse_ds_record
from iana_rzms_sdk.models import DigestType, SigningAlgorithm, TrustAnchor


def test_parse_valid_record() -> None:
    result = parse_ds_record("12345 13 2 abcdef0123")
    assert result.key_tag == 12345
    assert result.algorithm == SigningAlgorithm.ECDSAP256_SHA256
    assert result.digest_type == DigestType.SHA256
    assert result.digest == "abcdef0123"


def test_parse_digest_lowercased_and_joined() -> None:
    result = parse_ds_record("1 8 2 AB CD EF")
    assert result.digest == "abcdef"
    assert result.algorithm == SigningAlgorithm.RSASHA256


def test_parse_errors() -> None:
    with pytest.raises(DsRecordError, match="Invalid DS record format"):
        parse_ds_record("1 8 2")
    with pytest.raises(DsRecordError, match="Invalid keyTag"):
        parse_ds_record("nope 8 2 deadbeef")
    with pytest.raises(DsRecordError, match="Unsupported"):
        parse_ds_record("1 99 2 deadbeef")


def test_roundtrip() -> None:
    ds = "12345 13 2 abcdef0123"
    ta = parse_ds_record(ds)
    assert format_trust_anchor(ta) == ds
    assert TrustAnchor.from_ds_record(ds).to_ds_record() == ds


def test_format_unknown_falls_back_to_name() -> None:
    ta = TrustAnchor(
        algorithm="UNKNOWN_ALG",
        keyTag=1,
        digestType="SHA256",
        digest="ab",
    )
    out = format_trust_anchor(ta)
    assert "UNKNOWN_ALG" in out
    assert out.endswith(" 2 ab")
