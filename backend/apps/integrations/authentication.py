"""`Authorization: Bearer kramio_...` for integrations.

A key reaches the panel API with its role, but never the administration: members,
invitations, organizations, keys, the session endpoints, the storefront and provider
webhooks. Extensions keep keys out of their endpoints with `api_key_access = False`.
"""

from __future__ import annotations

from functools import cache

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

from backend.apps.extensions.base import extension_configs
from backend.apps.integrations.keys import PREFIX, find_key

BLOCKED_PREFIXES = (
    "/api/v1/identity/",
    "/api/v1/organizations/",
    "/api/v1/integrations/",
    "/api/v1/storefront/",
    "/api/v1/payments/",
)


@cache
def blocked_prefixes() -> tuple[str, ...]:
    extensions = tuple(
        f"/api/v1/{config.get_api_prefix()}/"
        for config in extension_configs()
        if config.api_urls and not config.api_key_access
    )
    return BLOCKED_PREFIXES + extensions


class ApiKeyAuthentication(BaseAuthentication):
    """Authenticates as the key's technical member; other Bearer tokens are not ours."""

    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if len(header) != 2 or header[0].lower() != b"bearer":
            return None
        token = header[1].decode("ascii", errors="replace")
        if not token.startswith(PREFIX):
            return None
        path = request._request.path
        if not path.startswith("/api/v1/") or path.startswith(blocked_prefixes()):
            raise PermissionDenied("API keys cannot use this endpoint.")
        key = find_key(token)
        if key is None:
            raise AuthenticationFailed("The API key is invalid, expired or revoked.")
        return key.membership.user, key

    def authenticate_header(self, request):
        # Only a request with a key gets 401 + WWW-Authenticate; others keep the session's 403.
        header = get_authorization_header(request).split()
        if len(header) == 2 and header[1].startswith(PREFIX.encode()):
            return 'Bearer realm="api"'
        return None
