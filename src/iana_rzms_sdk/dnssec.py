"""DNSSEC DS record parsing and formatting helpers."""

from __future__ import annotations

from iana_rzms_sdk.models import DigestType, SigningAlgorithm, TrustAnchor

# IANA DNSSEC algorithm numbers -> current RZMS OpenAPI spellings.
_ALGORITHM_BY_NUMBER: dict[int, SigningAlgorithm] = {
    3: SigningAlgorithm.DSA,
    5: SigningAlgorithm.RSASHA1,
    6: SigningAlgorithm.DSA_NSEC3_SHA1,
    7: SigningAlgorithm.RSASHA1_NSEC3_SHA1,
    8: SigningAlgorithm.RSASHA256,
    10: SigningAlgorithm.RSASHA512,
    12: SigningAlgorithm.ECC_GOST,
    13: SigningAlgorithm.ECDSAP256_SHA256,
    14: SigningAlgorithm.ECDSAP384_SHA384,
    15: SigningAlgorithm.ED25519,
    16: SigningAlgorithm.ED448,
}

_NUMBER_BY_ALGORITHM: dict[str, int] = {
    alg.value: number for number, alg in _ALGORITHM_BY_NUMBER.items()
}

_DIGEST_BY_NUMBER: dict[int, DigestType] = {
    1: DigestType.SHA1,
    2: DigestType.SHA256,
    3: DigestType.GOSTR341194,
    4: DigestType.SHA384,
}

_NUMBER_BY_DIGEST: dict[str, int] = {
    digest.value: number for number, digest in _DIGEST_BY_NUMBER.items()
}


class DsRecordError(ValueError):
    """Raised when a DS record string cannot be parsed."""


def parse_ds_record(ds: str) -> TrustAnchor:
    """Parse ``"<keyTag> <algorithm> <digestType> <digest>"`` into a TrustAnchor."""
    parts = ds.strip().split()
    if len(parts) < 4:
        msg = f"Invalid DS record format: {ds!r}"
        raise DsRecordError(msg)

    try:
        key_tag = int(parts[0])
    except ValueError as exc:
        msg = f"Invalid keyTag in DS record: {ds!r}"
        raise DsRecordError(msg) from exc

    try:
        algorithm_number = int(parts[1])
        digest_number = int(parts[2])
    except ValueError as exc:
        msg = f"Invalid algorithm or digest type in DS record: {ds!r}"
        raise DsRecordError(msg) from exc

    try:
        algorithm = _ALGORITHM_BY_NUMBER[algorithm_number]
        digest_type = _DIGEST_BY_NUMBER[digest_number]
    except KeyError as exc:
        msg = f"Unsupported algorithm or digest type in: {ds!r}"
        raise DsRecordError(msg) from exc

    digest = "".join(parts[3:]).lower()
    return TrustAnchor(
        algorithm=algorithm,
        keyTag=key_tag,
        digestType=digest_type,
        digest=digest,
    )


def format_trust_anchor(ta: TrustAnchor) -> str:
    """Format a TrustAnchor back into a DS record string."""
    algorithm = ta.algorithm.value if isinstance(ta.algorithm, SigningAlgorithm) else ta.algorithm
    digest_type = ta.digest_type.value if isinstance(ta.digest_type, DigestType) else ta.digest_type

    alg_value: int | str
    if algorithm is None:
        alg_value = ""
    else:
        alg_key = str(algorithm).replace("-", "_").upper()
        alg_value = _NUMBER_BY_ALGORITHM.get(alg_key, alg_key)

    digest_value: int | str
    if digest_type is None:
        digest_value = ""
    else:
        digest_key = str(digest_type).replace("-", "_").upper()
        digest_value = _NUMBER_BY_DIGEST.get(digest_key, digest_key)

    key_tag = "" if ta.key_tag is None else ta.key_tag
    digest = "" if ta.digest is None else str(ta.digest).lower()
    return f"{key_tag} {alg_value} {digest_value} {digest}"
