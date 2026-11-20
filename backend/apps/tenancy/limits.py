"""Plan-limit hook.

The Core has no limits. A subscription module (Pro) registers a checker, and the Core
calls `enforce_limit()` before it creates a limited resource:

    def check(organization, resource):
        if resource == Resource.STORES and organization.stores.count() >= plan_limit(...):
            raise LimitExceeded(resource, limit=3)

    register_limit_checker(check)
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException


class Resource:
    STORES = "stores"
    PRODUCTS = "products"
    MEMBERS = "members"


class LimitExceeded(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "plan_limit_reached"

    def __init__(self, resource: str, limit: int | None = None, detail: str | None = None):
        self.resource = resource
        self.limit = limit
        message = detail or f"Your plan does not allow more {resource}. Upgrade the plan."
        super().__init__(message)
        # Response body {"detail", "code", "resource", "limit"}, so the UI can offer an upgrade.
        # Set directly: APIException would turn every value (also the int/None limit) into text.
        body: dict[str, Any] = {
            "detail": message,
            "code": self.default_code,
            "resource": resource,
            "limit": limit,
        }
        self.detail = body


LimitChecker = Callable[[Any, str], None]
_CHECKERS: list[LimitChecker] = []


def register_limit_checker(checker: LimitChecker) -> None:
    if checker not in _CHECKERS:
        _CHECKERS.append(checker)


def unregister_limit_checker(checker: LimitChecker) -> None:
    if checker in _CHECKERS:
        _CHECKERS.remove(checker)


def enforce_limit(organization: Any, resource: str) -> None:
    """Raise LimitExceeded (HTTP 403) when a registered checker refuses one more `resource`."""
    for checker in tuple(_CHECKERS):
        checker(organization, resource)
