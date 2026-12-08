"""Compare local models against the published OpenAPI spec.

Marked ``network`` so it is skipped in normal local/CI PR runs unless requested.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.request import urlopen

import pytest

from iana_rzms_sdk.models import (
    ChangeRequestField,
    ChangeRequestStatus,
    DigestType,
    RequestType,
    SigningAlgorithm,
    ThresholdKind,
)

SPEC_URL = "https://iana-org.github.io/rzm-api/spec/tld-manager.json"

EXPECTED_PATHS = {
    ("get", "/domains"),
    ("get", "/domains/{domain}"),
    ("post", "/domains/{domain}/update"),
    ("post", "/domains/{domain}/update-dry-run"),
    ("get", "/requests"),
    ("get", "/requests/{requestId}"),
    ("post", "/requests/{requestId}/approve"),
    ("post", "/requests/{requestId}/reject"),
    ("post", "/requests/{requestId}/withdraw"),
}


def _load_spec() -> dict[str, Any]:
    with urlopen(SPEC_URL, timeout=30) as response:
        return json.load(response)


@pytest.mark.network
def test_spec_operations_and_enums_match_sdk() -> None:
    spec = _load_spec()
    paths = spec["paths"]
    found: set[tuple[str, str]] = set()
    for path, methods in paths.items():
        for method, operation in methods.items():
            if not isinstance(operation, dict):
                continue
            found.add((method.lower(), path))
    assert found == EXPECTED_PATHS

    trust_anchor = spec["components"]["schemas"]["Trust_Anchor"]["properties"]
    assert set(trust_anchor["algorithm"]["enum"]) == {a.value for a in SigningAlgorithm}
    assert set(trust_anchor["digestType"]["enum"]) == {d.value for d in DigestType}

    status_param = paths["/requests"]["get"]["parameters"][0]["schema"]["enum"]
    assert set(status_param) == {s.value for s in ChangeRequestStatus}

    fields_param = paths["/requests"]["get"]["parameters"][1]["schema"]["items"]["enum"]
    assert set(fields_param) == {f.value for f in ChangeRequestField}

    thresholds = spec["components"]["schemas"][
        "getDomain_200_response_authorizationPolicy_thresholds_inner"
    ]["properties"]
    assert set(thresholds["requestType"]["enum"]) == {r.value for r in RequestType}
    threshold_schema = thresholds["threshold"]
    if "$ref" in threshold_schema:
        ref_name = threshold_schema["$ref"].rsplit("/", 1)[-1]
        threshold_props = spec["components"]["schemas"][ref_name]["properties"]
    else:
        threshold_props = threshold_schema["properties"]
    threshold_type = threshold_props["type"]["enum"]
    assert set(threshold_type) == {t.value for t in ThresholdKind}

    # Current list responses are wrapped objects.
    domains_schema = paths["/domains"]["get"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ]
    assert domains_schema["$ref"].endswith("DomainsResponse")
    requests_schema = paths["/requests"]["get"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ]
    assert requests_schema["$ref"].endswith("ChangeRequestsResponse")
