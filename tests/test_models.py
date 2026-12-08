import pytest
from pydantic import ValidationError

from iana_rzms_sdk.models import (
    Domain,
    DomainUpdate,
    Environment,
    SigningAlgorithm,
    TrustAnchorChanges,
    TrustAnchorUpdate,
)


def test_environment_base_urls() -> None:
    assert Environment.OTE.base_url.endswith("/v1")
    assert "ote" in Environment.OTE.base_url
    assert Environment.PRODUCTION.base_url.startswith("https://rzm.iana.org")


def test_domain_accepts_unknown_fields() -> None:
    domain = Domain.model_validate({"name": "example", "unexpected": True})
    assert domain.name == "example"


def test_domain_update_forbids_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        DomainUpdate.model_validate({"notAField": 1})


def test_domain_update_excludes_unset() -> None:
    update = DomainUpdate(
        trust_anchors=TrustAnchorChanges(
            add=[
                TrustAnchorUpdate(
                    algorithm=SigningAlgorithm.RSASHA256,
                    keyTag=1,
                    digestType="SHA256",
                    digest="ab",
                )
            ]
        )
    )
    payload = update.to_api_dict()
    assert set(payload) == {"trustAnchors"}
    assert payload["trustAnchors"]["add"][0]["algorithm"] == "RSASHA256"
