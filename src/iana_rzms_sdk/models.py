"""Pydantic models and enums for the RZMS TLD Manager API."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Environment(StrEnum):
    """Known RZMS environments."""

    OTE = "ote"
    PRODUCTION = "production"

    @property
    def base_url(self) -> str:
        if self is Environment.OTE:
            return "https://rzm-ote.iana.org/v1"
        return "https://rzm.iana.org/v1"


class ChangeRequestStatus(StrEnum):
    OPEN = "OPEN"
    ACTIONABLE = "ACTIONABLE"
    CLOSED = "CLOSED"
    ALL = "ALL"


class ChangeRequestField(StrEnum):
    DOMAIN = "DOMAIN"
    STATE = "STATE"
    CHANGES = "CHANGES"
    CLIENT_REQUEST_ID = "CLIENT_REQUEST_ID"


class SigningAlgorithm(StrEnum):
    """DNSSEC algorithms as spelled in the current RZMS OpenAPI spec."""

    DSA = "DSA"
    RSASHA1 = "RSASHA1"
    DSA_NSEC3_SHA1 = "DSA_NSEC3_SHA1"
    RSASHA1_NSEC3_SHA1 = "RSASHA1_NSEC3_SHA1"
    RSASHA256 = "RSASHA256"
    RSASHA512 = "RSASHA512"
    ECC_GOST = "ECC_GOST"
    ECDSAP256_SHA256 = "ECDSAP256_SHA256"
    ECDSAP384_SHA384 = "ECDSAP384_SHA384"
    ED25519 = "ED25519"
    ED448 = "ED448"


class DigestType(StrEnum):
    SHA1 = "SHA1"
    SHA256 = "SHA256"
    GOSTR341194 = "GOSTR341194"
    SHA384 = "SHA384"


class RequestType(StrEnum):
    AUTH_POLICY = "AUTH_POLICY"
    CONTACTS_OTHER = "CONTACTS_OTHER"
    KSK_ROLLOVER = "KSK_ROLLOVER"
    TECHNICAL = "TECHNICAL"
    TRANSFER_REVOCATION = "TRANSFER_REVOCATION"


class ThresholdKind(StrEnum):
    ALL = "ALL"
    MAJORITY = "MAJORITY"
    LIMIT = "LIMIT"


class CamelModel(BaseModel):
    """Base model that accepts/emits camelCase wire fields."""

    model_config = ConfigDict(
        populate_by_name=True,
        extra="ignore",
        use_enum_values=False,
    )


class StrictCamelModel(CamelModel):
    """Request model that rejects unknown fields."""

    model_config = ConfigDict(
        populate_by_name=True,
        extra="forbid",
        use_enum_values=False,
    )


class Address(CamelModel):
    street_address: str | None = Field(default=None, alias="streetAddress")
    city: str | None = None
    state: str | None = None
    postal_code: str | None = Field(default=None, alias="postalCode")
    country_code: str | None = Field(default=None, alias="countryCode")
    country: str | None = None


class Organization(CamelModel):
    organization_name: str | None = Field(default=None, alias="organizationName")
    address: Address | None = None


class Contact(CamelModel):
    name: str | None = None
    organization_name: str | None = Field(default=None, alias="organizationName")
    address: Address | None = None
    email: str | None = None
    phone: str | None = None
    fax: str | None = None


class NameServer(CamelModel):
    hostname: str | None = None
    ip_addresses: list[str] | None = Field(default=None, alias="ipAddresses")


class TrustAnchor(CamelModel):
    algorithm: SigningAlgorithm | str | None = None
    key_tag: int | None = Field(default=None, alias="keyTag")
    digest_type: DigestType | str | None = Field(default=None, alias="digestType")
    digest: str | None = None

    @classmethod
    def from_ds_record(cls, ds: str) -> TrustAnchor:
        from iana_rzms_sdk import dnssec

        return dnssec.parse_ds_record(ds)

    def to_ds_record(self) -> str:
        from iana_rzms_sdk import dnssec

        return dnssec.format_trust_anchor(self)


class Threshold(CamelModel):
    type: ThresholdKind | str | None = None
    limit: int | None = None


class AuthThreshold(CamelModel):
    request_type: RequestType | str | None = Field(default=None, alias="requestType")
    threshold: Threshold | None = None


class PolicyUser(CamelModel):
    first_name: str | None = Field(default=None, alias="firstName")
    last_name: str | None = Field(default=None, alias="lastName")
    email: str | None = None
    permissions: list[RequestType | str] | None = None


class AuthorizationPolicy(CamelModel):
    thresholds: list[AuthThreshold] | None = None
    users: list[PolicyUser] | None = None


class Domain(CamelModel):
    name: str | None = None
    organization: Organization | None = None
    administrative_contact: Contact | None = Field(default=None, alias="administrativeContact")
    technical_contact: Contact | None = Field(default=None, alias="technicalContact")
    name_servers: list[NameServer] | None = Field(default=None, alias="nameServers")
    trust_anchors: list[TrustAnchor] | None = Field(default=None, alias="trustAnchors")
    rdap_servers: list[str] | None = Field(default=None, alias="rdapServers")
    whois_server: str | None = Field(default=None, alias="whoisServer")
    registry_url: str | None = Field(default=None, alias="registryURL")
    authorization_policy: AuthorizationPolicy | None = Field(
        default=None, alias="authorizationPolicy"
    )


class ChangeRequestChange(CamelModel):
    field: str | None = None
    description: list[str] | None = None


class ChangeRequest(CamelModel):
    id: str | None = None
    domain: str | None = None
    status: str | None = None
    client_request_id: str | None = Field(default=None, alias="clientRequestId")
    changes: list[ChangeRequestChange] | None = None


class DomainsResponse(CamelModel):
    domains: list[str]


class ChangeRequestsResponse(CamelModel):
    requests: list[ChangeRequest]


class DomainChangeResponse(CamelModel):
    change_requests: list[ChangeRequest] | None = Field(default=None, alias="changeRequests")


class Comment(StrictCamelModel):
    comment: str | None = None


class AddressUpdate(StrictCamelModel):
    street_address: str | None = Field(default=None, alias="streetAddress")
    city: str | None = None
    state: str | None = None
    postal_code: str | None = Field(default=None, alias="postalCode")
    country_code: str | None = Field(default=None, alias="countryCode")


class OrganizationUpdate(StrictCamelModel):
    organization_name: str | None = Field(default=None, alias="organizationName")
    address: AddressUpdate | None = None


class ContactUpdate(StrictCamelModel):
    name: str | None = None
    organization_name: str | None = Field(default=None, alias="organizationName")
    address: AddressUpdate | None = None
    email: str | None = None
    phone: str | None = None
    fax: str | None = None


class NameServerUpdate(StrictCamelModel):
    hostname: str
    ip_addresses: list[str] | None = Field(default=None, alias="ipAddresses")


class NameServerChanges(StrictCamelModel):
    add: list[NameServerUpdate] | None = None
    update: list[NameServerUpdate] | None = None
    remove: list[NameServerUpdate] | None = None


class TrustAnchorUpdate(StrictCamelModel):
    algorithm: SigningAlgorithm
    key_tag: Annotated[int, Field(ge=0, le=65535, alias="keyTag")]
    digest_type: DigestType = Field(alias="digestType")
    digest: str


class TrustAnchorChanges(StrictCamelModel):
    add: list[TrustAnchorUpdate] | None = None
    remove: list[TrustAnchorUpdate] | None = None
    replace: list[TrustAnchorUpdate] | None = None


class RdapServerChanges(StrictCamelModel):
    add: list[str] | None = None
    remove: list[str] | None = None
    replace: list[str] | None = None


class ThresholdUpdate(StrictCamelModel):
    type: ThresholdKind
    limit: int | None = None


class AuthThresholdUpdate(StrictCamelModel):
    request_type: RequestType = Field(alias="requestType")
    threshold: ThresholdUpdate


class PolicyUserUpdate(StrictCamelModel):
    first_name: str | None = Field(default=None, alias="firstName")
    last_name: str | None = Field(default=None, alias="lastName")
    email: str | None = None
    permissions: list[RequestType] | None = None


class PolicyUserChanges(StrictCamelModel):
    add: list[PolicyUserUpdate] | None = None
    update: list[PolicyUserUpdate] | None = None
    remove: list[PolicyUserUpdate] | None = None


class AuthorizationPolicyUpdate(StrictCamelModel):
    thresholds: list[AuthThresholdUpdate] | None = None
    users: PolicyUserChanges | None = None


class DomainUpdate(StrictCamelModel):
    """Payload for domain update / update-dry-run."""

    client_request_id: str | None = Field(default=None, alias="clientRequestId")
    organization: OrganizationUpdate | None = None
    administrative_contact: ContactUpdate | None = Field(
        default=None, alias="administrativeContact"
    )
    technical_contact: ContactUpdate | None = Field(default=None, alias="technicalContact")
    name_servers: NameServerChanges | None = Field(default=None, alias="nameServers")
    trust_anchors: TrustAnchorChanges | None = Field(default=None, alias="trustAnchors")
    rdap_servers: RdapServerChanges | None = Field(default=None, alias="rdapServers")
    whois_server: str | None = Field(default=None, alias="whoisServer")
    registry_url: str | None = Field(default=None, alias="registryURL")
    authorization_policy: AuthorizationPolicyUpdate | None = Field(
        default=None, alias="authorizationPolicy"
    )

    def to_api_dict(self) -> dict[str, Any]:
        """Serialize excluding unset fields, using wire aliases."""
        return self.model_dump(by_alias=True, exclude_none=True, mode="json")


WireEnvironment = Environment | Literal["ote", "production"] | str
