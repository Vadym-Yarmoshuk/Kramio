"""Platform roles (Django groups), separate from organization roles.

A platform operator runs the SaaS platform itself: Root (the superuser created by
`bootstrap_root`) or a member of the `Admin` group. Operators do not get access to an
organization's data through this role; modules (for example the Pro operator panel)
decide what operators may see.
"""

from typing import Any

from rest_framework.permissions import BasePermission

PLATFORM_OPERATOR_GROUPS = ("Root", "Admin")


def is_platform_operator(user: Any) -> bool:
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return False
    return bool(user.is_superuser or user.groups.filter(name__in=PLATFORM_OPERATOR_GROUPS).exists())


class IsPlatformOperator(BasePermission):
    message = "Only platform operators can do this."

    def has_permission(self, request: Any, view: Any) -> bool:
        return is_platform_operator(request.user)
