"""Typing smoke checks exercised by ty / static checkers."""

from __future__ import annotations

from typing import assert_type

from iana_rzms_sdk import (
    AsyncRzmsClient,
    ChangeRequest,
    Domain,
    DomainUpdate,
    Environment,
    RzmsClient,
    TrustAnchor,
)


def _sync_types(client: RzmsClient) -> None:
    assert_type(client.list_domains(), list[str])
    assert_type(client.get_domain("example"), Domain)
    assert_type(client.preview_domain_update("example", DomainUpdate()), Domain)
    assert_type(client.update_domain("example", DomainUpdate()), list[ChangeRequest])
    assert_type(TrustAnchor.from_ds_record("1 8 2 ab"), TrustAnchor)


async def _async_types(client: AsyncRzmsClient) -> None:
    assert_type(await client.list_domains(), list[str])
    assert_type(await client.get_domain("example"), Domain)


def test_typing_helpers_importable() -> None:
    # Runtime smoke only; assert_type is erased.
    assert Environment.OTE.value == "ote"
    assert callable(RzmsClient)
    assert callable(AsyncRzmsClient)
