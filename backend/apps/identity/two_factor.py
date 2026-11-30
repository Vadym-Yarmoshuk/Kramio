"""Two-step verification of the panel session (plan U2.14).

Keycloak puts the sign-in methods into the ID token's `amr` claim. Each step of the
realm's "kramio browser" flow has a reference: `pwd` (password), `otp` (authenticator
app) and `hwk` (security key or passkey). The token is verified when the user signs in
and the session keeps it (`OIDC_STORE_ID_TOKEN`), so reading it here is safe: the client
cannot change a server-side session.
"""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any

SESSION_ID_TOKEN = "oidc_id_token"
SECOND_FACTORS = frozenset({"otp", "hwk"})

# `?setup=` of the sign-in URL: Keycloak's application-initiated actions.
SETUP_ACTIONS = {"otp": "CONFIGURE_TOTP", "webauthn": "webauthn-register"}


def sign_in_methods(request: Any) -> list[str]:
    """The `amr` values of the session's sign-in; empty without an OIDC sign-in."""
    session = getattr(request, "session", None)
    token = session.get(SESSION_ID_TOKEN) if session is not None else None
    if not isinstance(token, str):
        return []
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except IndexError, ValueError, binascii.Error:
        return []
    methods = claims.get("amr") if isinstance(claims, dict) else None
    if not isinstance(methods, list):
        return []
    return [method for method in methods if isinstance(method, str)]


def used_second_factor(request: Any) -> bool:
    """True when the session's sign-in used an authenticator app, a key or a passkey."""
    return not SECOND_FACTORS.isdisjoint(sign_in_methods(request))
