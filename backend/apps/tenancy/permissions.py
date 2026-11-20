"""DRF permission classes for merchant-panel views."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import SAFE_METHODS, BasePermission

from backend.apps.tenancy.capabilities import roles_for
from backend.apps.tenancy.context import current_tenant

ROLE_DENIED = "Your organization role does not allow this action."


class TenantMember(BasePermission):
    """Signed in, with an active membership in the session's organization (else 400)."""

    def has_permission(self, request: Any, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        current_tenant(request)  # raises NoActiveOrganization
        return True


def allows(capability: str, *, methods: frozenset[str] | None = None) -> type[BasePermission]:
    """Permission class: the member's role must have `capability` for `methods`.

    By default only unsafe methods (POST, PUT, PATCH, DELETE) are checked, so every
    member can read and only allowed roles can write. Pass `methods=ALL_METHODS` for
    reads that also need the capability. Use after `TenantMember`.
    """
    roles_for(capability)  # fail fast on a typo when the module is imported
    checked = methods

    class _Allows(BasePermission):
        message = ROLE_DENIED

        def has_permission(self, request: Any, view: Any) -> bool:
            applies = (
                request.method not in SAFE_METHODS
                if checked is None
                else (request.method in checked)
            )
            return not applies or current_tenant(request).can(capability)

    _Allows.__name__ = f"Allows[{capability}]"
    _Allows.__qualname__ = _Allows.__name__
    return _Allows


ALL_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"})


def tenant_permissions(capability: str | None = None) -> list[type[BasePermission]]:
    """`[TenantMember]`, plus `allows(capability)` for writes when a capability is given."""
    if capability is None:
        return [TenantMember]
    return [TenantMember, allows(capability)]
