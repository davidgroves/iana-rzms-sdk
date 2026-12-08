"""Shared test helpers (imported by test modules)."""

from __future__ import annotations

import json
from typing import Any

import httpx

TEST_TOKEN = "rzms_testtoken1234567890"
TEST_BASE = "https://rzm.test.example/v1"


def make_response(
    request: httpx.Request,
    *,
    status: int = 200,
    body: Any = None,
    text: str | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    if text is not None:
        content = text.encode("utf-8")
    elif body is not None:
        content = json.dumps(body).encode("utf-8")
    else:
        content = b""
    response_headers = {"content-type": "application/json"}
    if headers:
        response_headers.update(headers)
    return httpx.Response(
        status_code=status,
        headers=response_headers,
        content=content,
        request=request,
    )
