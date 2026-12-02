"""What each organization role may change.

Reads are open to every active member; capabilities guard writes (and the few reads
that expose other people's data, such as the member list). The frontend mirrors this
table in `frontend/src/session/permissions.ts`; keep both in sync.

Pro modules add their own capabilities with `register_capability()`.
"""

from __future__ import annotations

from collections.abc import Iterable

from backend.apps.organizations.models import Membership

Role = Membership.Role

_MANAGERS = frozenset({Role.OWNER, Role.ADMIN, Role.MANAGER})


class Capability:
    """Names of the built-in capabilities. Values are stable strings, usable by modules."""

    MANAGE_CATALOG = "manage_catalog"
    MANAGE_STORES = "manage_stores"
    MANAGE_ORDERS = "manage_orders"
    MANAGE_CUSTOMERS = "manage_customers"
    ADJUST_STOCK = "adjust_stock"
    MANAGE_WAREHOUSES = "manage_warehouses"
    RECORD_PAYMENTS = "record_payments"
    MANAGE_MEMBERS = "manage_members"
    VIEW_REPORTS = "view_reports"


_REGISTRY: dict[str, frozenset[str]] = {
    Capability.MANAGE_CATALOG: _MANAGERS,
    Capability.MANAGE_STORES: _MANAGERS,
    Capability.MANAGE_ORDERS: _MANAGERS | {Role.SALES},
    Capability.MANAGE_CUSTOMERS: _MANAGERS | {Role.SALES},
    Capability.ADJUST_STOCK: _MANAGERS | {Role.WAREHOUSE},
    Capability.MANAGE_WAREHOUSES: _MANAGERS,
    Capability.RECORD_PAYMENTS: _MANAGERS | {Role.ACCOUNTANT},
    Capability.MANAGE_MEMBERS: frozenset({Role.OWNER, Role.ADMIN}),
    # Sales reports (plan U3.18): totals, VAT and refunds, no personal data.
    Capability.VIEW_REPORTS: _MANAGERS | {Role.ACCOUNTANT},
}


def register_capability(name: str, roles: Iterable[str]) -> None:
    """Add a capability for a module. Re-registering the same roles is a no-op."""
    roles = frozenset(roles)
    unknown = roles - set(Role.values)
    if unknown:
        raise ValueError(f"Unknown organization roles: {sorted(unknown)}")
    existing = _REGISTRY.get(name)
    if existing is not None and existing != roles:
        raise ValueError(f"Capability {name!r} is already registered with other roles.")
    _REGISTRY[name] = roles


def roles_for(capability: str) -> frozenset[str]:
    try:
        return _REGISTRY[capability]
    except KeyError:
        raise LookupError(f"Unknown capability {capability!r}.") from None


def role_allows(role: str, capability: str) -> bool:
    return role in roles_for(capability)


def capability_table() -> dict[str, list[str]]:
    """Capability → sorted roles; used by tests and documentation."""
    return {name: sorted(roles) for name, roles in sorted(_REGISTRY.items())}
