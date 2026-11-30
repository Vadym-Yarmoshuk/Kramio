"""Resolve the active organization for a request.

The organization is chosen on the server (session key set by the identity and
organizations APIs) and is re-checked against an active membership on every request.
The client never supplies the tenant ID.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from django.http import HttpRequest
from rest_framework import status
from rest_framework.exceptions import APIException

from backend.apps.identity.two_factor import used_second_factor
from backend.apps.organizations.models import Membership, Organization
from backend.apps.tenancy.capabilities import role_allows

SESSION_KEY = "active_organization_id"
_CACHE_ATTR = "_kramio_tenant"
_MISSING = object()


class NoActiveOrganization(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Select an active organization first."
    default_code = "no_active_organization"


class TwoFactorRequired(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = (
        "This organization requires two-step verification. "
        "Sign in again with an authenticator app, a security key or a passkey."
    )
    default_code = "two_factor_required"

    def __init__(self) -> None:
        # The panel tells this 403 from a role error by `code` and shows the setup page.
        super().__init__({"detail": self.default_detail, "code": self.default_code})


@dataclass(frozen=True)
class TenantContext:
    """The signed-in user's active membership in the selected organization."""

    membership: Membership

    @property
    def organization(self) -> Organization:
        return self.membership.organization

    @property
    def organization_id(self) -> Any:
        return self.membership.organization_id

    @property
    def role(self) -> str:
        return self.membership.role

    @property
    def user(self) -> Any:
        return self.membership.user

    def can(self, capability: str) -> bool:
        return role_allows(self.role, capability)


def active_membership(user: Any, organization_id: Any) -> Membership | None:
    """Active membership of `user` in an active organization, or None."""
    if not organization_id or not getattr(user, "is_authenticated", False):
        return None
    return (
        Membership.objects.select_related("organization", "user")
        .filter(
            organization_id=organization_id,
            organization__status=Organization.Status.ACTIVE,
            user=user,
            status=Membership.Status.ACTIVE,
        )
        .first()
    )


def _http_request(request: Any) -> HttpRequest:
    # DRF wraps the Django request; cache on the Django object so both see one value.
    return getattr(request, "_request", request)


def find_tenant(request: Any) -> TenantContext | None:
    """Tenant of the session's selected organization, or None. Cached per request."""
    http_request = _http_request(request)
    cached = getattr(http_request, _CACHE_ATTR, _MISSING)
    if cached is not _MISSING:
        return cast(TenantContext | None, cached)
    # A request signed with an organization API key acts as the key's technical member;
    # the session (and its selected organization) plays no part then.
    key_membership = getattr(getattr(request, "auth", None), "tenant_membership", None)
    if key_membership is not None:
        membership = key_membership
    else:
        membership = active_membership(request.user, request.session.get(SESSION_KEY))
    tenant = TenantContext(membership) if membership else None
    setattr(http_request, _CACHE_ATTR, tenant)
    return tenant


def current_tenant(request: Any) -> TenantContext:
    """Tenant for a view protected by `TenantMember`.

    Raises 400 when no organization is selected, and 403 when the organization requires
    two-step verification and the session did not use it.
    """
    tenant = find_tenant(request)
    if tenant is None:
        raise NoActiveOrganization()
    enforce_two_factor(request, tenant)
    return tenant


def enforce_two_factor(request: Any, tenant: TenantContext) -> None:
    """Raise 403 when the organization requires a second factor the session did not use.

    API keys are not affected: they act as the key's technical member, not as a person.
    """
    if not tenant.organization.require_two_factor:
        return
    if getattr(getattr(request, "auth", None), "tenant_membership", None) is not None:
        return
    if used_second_factor(_http_request(request)):
        return
    raise TwoFactorRequired()


def select_organization(request: Any, organization_id: Any) -> None:
    """Make `organization_id` the session's active organization (caller checked membership)."""
    request.session[SESSION_KEY] = str(organization_id)
    http_request = _http_request(request)
    if hasattr(http_request, _CACHE_ATTR):
        delattr(http_request, _CACHE_ATTR)


def clear_organization(request: Any) -> None:
    request.session.pop(SESSION_KEY, None)
    http_request = _http_request(request)
    if hasattr(http_request, _CACHE_ATTR):
        delattr(http_request, _CACHE_ATTR)


def tenant_for_organization(user: Any, organization_id: Any) -> TenantContext | None:
    """Tenant for an organization named in the URL (organization management endpoints)."""
    membership = active_membership(user, organization_id)
    return TenantContext(membership) if membership else None
