"""DRF setup for the public storefront API (guests, no session login).

`@api_view` marks views CSRF-exempt, and DRF checks CSRF only for session-authenticated
users. The guest cart and checkout rely on cookies, so CsrfProtected runs Django's CSRF
check explicitly for unsafe methods, exactly as the CSRF middleware did before.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from rest_framework.authentication import CSRFCheck
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import SAFE_METHODS, BasePermission


class CsrfProtected(BasePermission):
    message = "CSRF verification failed. Send the csrftoken cookie value as X-CSRFToken."

    def has_permission(self, request: Any, view: Any) -> bool:
        if request.method in SAFE_METHODS:
            return True
        check = CSRFCheck(lambda _request: None)  # type: ignore[arg-type]
        check.process_request(request._request)
        reason = check.process_view(request._request, None, (), {})  # type: ignore[arg-type]
        return reason is None


def storefront_api(methods: Sequence[str]) -> Callable[[Callable[..., Any]], Any]:
    """`@api_view` for public storefront endpoints: no login, CSRF on unsafe methods.

    Put `@extend_schema(...)` above it, like on any other API view.
    """

    def decorator(view: Callable[..., Any]) -> Any:
        view = permission_classes([CsrfProtected])(view)
        view = authentication_classes([])(view)
        return api_view(list(methods))(view)

    return decorator
