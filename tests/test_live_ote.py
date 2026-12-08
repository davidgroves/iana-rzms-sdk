"""Optional live smoke tests against RZMS OTE.

Requires ``RZMS_OTE_TOKEN``. Never mutates production and never submits
change requests — only reads plus one dry-run preview.
"""

from __future__ import annotations

import os

import pytest

from iana_rzms_sdk import DomainUpdate, Environment, RzmsClient

pytestmark = pytest.mark.live


@pytest.fixture
def ote_token() -> str:
    token = os.environ.get("RZMS_OTE_TOKEN")
    if not token:
        pytest.skip("RZMS_OTE_TOKEN not set")
    return token


def test_live_ote_readonly_and_dry_run(ote_token: str) -> None:
    with RzmsClient(token=ote_token, environment=Environment.OTE) as client:
        assert "rzm-ote.iana.org" in client.base_url
        domains = client.list_domains()
        assert isinstance(domains, list)
        if not domains:
            pytest.skip("OTE account has no domains")
        domain_name = domains[0]
        domain = client.get_domain(domain_name)
        assert domain.name
        requests = client.list_change_requests("OPEN")
        assert isinstance(requests, list)
        # Empty update dry-run should still round-trip as a Domain preview.
        preview = client.preview_domain_update(domain_name, DomainUpdate())
        assert preview.name is not None
