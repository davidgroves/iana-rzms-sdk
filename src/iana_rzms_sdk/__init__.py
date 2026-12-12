"""Typed Python SDK for the IANA Root Zone Management System (RZMS) API."""

from __future__ import annotations

import importlib.metadata

from iana_rzms_sdk._client import AsyncRzmsClient, RzmsClient
from iana_rzms_sdk.dnssec import DsRecordError, format_trust_anchor, parse_ds_record
from iana_rzms_sdk.errors import (
    ApiError,
    AuthenticationError,
    BadRequestError,
    ConfigurationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ResponseParseError,
    RzmsError,
    ServerError,
    TransportError,
    UpgradeRequiredError,
    ValidationError,
)
from iana_rzms_sdk.models import (
    Address,
    AuthorizationPolicy,
    AuthorizationPolicyUpdate,
    ChangeRequest,
    ChangeRequestField,
    ChangeRequestStatus,
    Contact,
    DigestType,
    Domain,
    DomainUpdate,
    Environment,
    NameServer,
    NameServerChanges,
    Organization,
    RequestType,
    SigningAlgorithm,
    ThresholdKind,
    TrustAnchor,
    TrustAnchorChanges,
    TrustAnchorUpdate,
)

try:
    __version__ = importlib.metadata.version("iana-rzms-sdk")
except importlib.metadata.PackageNotFoundError:  # pragma: no cover
    __version__ = "0.0.0"

__all__ = [
    "Address",
    "ApiError",
    "AsyncRzmsClient",
    "AuthenticationError",
    "AuthorizationPolicy",
    "AuthorizationPolicyUpdate",
    "BadRequestError",
    "ChangeRequest",
    "ChangeRequestField",
    "ChangeRequestStatus",
    "ConfigurationError",
    "ConflictError",
    "Contact",
    "DigestType",
    "Domain",
    "DomainUpdate",
    "DsRecordError",
    "Environment",
    "ForbiddenError",
    "NameServer",
    "NameServerChanges",
    "NotFoundError",
    "Organization",
    "RateLimitError",
    "RequestType",
    "ResponseParseError",
    "RzmsClient",
    "RzmsError",
    "ServerError",
    "SigningAlgorithm",
    "ThresholdKind",
    "TransportError",
    "TrustAnchor",
    "TrustAnchorChanges",
    "TrustAnchorUpdate",
    "UpgradeRequiredError",
    "ValidationError",
    "__version__",
    "format_trust_anchor",
    "parse_ds_record",
]
