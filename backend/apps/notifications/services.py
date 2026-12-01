"""Create panel notifications for the members whose role handles the matter (plan U3.16)."""

from __future__ import annotations

from collections.abc import Iterable

from backend.apps.notifications.models import Notification
from backend.apps.organizations.models import Membership
from backend.apps.tenancy.capabilities import roles_for


def recipients(organization_id, capabilities: Iterable[str]) -> list:
    """Active people (not API keys) whose role has any of the capabilities."""
    roles: set[str] = set()
    for capability in capabilities:
        roles |= roles_for(capability)
    return list(
        Membership.objects.filter(
            organization_id=organization_id,
            status=Membership.Status.ACTIVE,
            role__in=roles,
            user__is_service_account=False,
            user__is_active=True,
        ).values_list("user_id", flat=True)
    )


def notify(
    organization_id,
    kind: str,
    *,
    capabilities: Iterable[str],
    params: dict | None = None,
    link: str = "",
    event_id=None,
) -> int:
    """One notification per recipient; a repeated event adds nothing. Returns the count."""
    rows = [
        Notification(
            organization_id=organization_id,
            user_id=user_id,
            kind=kind,
            params=params or {},
            link=link,
            event_id=event_id,
        )
        for user_id in recipients(organization_id, capabilities)
    ]
    Notification.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)
