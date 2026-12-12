"""Version metadata checks."""

from __future__ import annotations

import re

import iana_rzms_sdk


def test_version_is_pep440_local_or_release() -> None:
    version = iana_rzms_sdk.__version__
    assert version
    # release: 0.1.0  |  local: 0.1.0+abc1234  |  fallback: 0.0.0
    assert re.fullmatch(r"\d+\.\d+\.\d+(\+[0-9a-f]+)?", version)
