"""Buyer sign-in: OpenID Connect authorization code flow with PKCE against the buyer realm.

The browser goes to Keycloak and back to one callback on the storefront host. The code is
exchanged server to server (the internal Keycloak URL); the buyer's identity comes from
the userinfo endpoint of the same back channel, so no token is ever handled by the
browser. The session keeps only the buyer account ID and, for sign-out, the ID token.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from typing import Any
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

from backend.apps.buyers.models import BuyerAccount

logger = logging.getLogger(__name__)

SESSION_BUYER = "buyer_account_id"
SESSION_ID_TOKEN = "buyer_id_token"
SESSION_FLOW = "buyer_oidc_flow"
CALLBACK_PATH = "/api/v1/storefront/auth/callback/"
TIMEOUT = 10


class SignInError(Exception):
    """The sign-in did not finish; the message is for the buyer."""


def callback_url() -> str:
    return f"{settings.STOREFRONT_BASE_URL}{CALLBACK_PATH}"


def safe_next(value: str, store_id: str) -> str:
    """Only paths of the storefront: never another host (no open redirect)."""
    if (
        value.startswith("/store/")
        and value.isprintable()
        and "\\" not in value
        and "//" not in value
    ):
        return value
    return f"/store/{store_id}/account"


def start(
    session, *, store_id: str, next_path: str, register: bool = False, delete: bool = False
) -> str:
    """Remember the flow in the session and return the Keycloak URL to send the buyer to.

    `delete` asks Keycloak to delete the buyer's sign-in account (application-initiated
    action `delete_account`: Keycloak asks the buyer to confirm)."""
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    session[SESSION_FLOW] = {
        "state": state,
        "verifier": verifier,
        "next": safe_next(next_path, store_id),
        "store_id": store_id,
        "delete": delete,
    }
    endpoint = "registrations" if register else "auth"
    params = {
        "client_id": settings.BUYER_OIDC_CLIENT_ID,
        "response_type": "code",
        "scope": "openid email profile",
        "redirect_uri": callback_url(),
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
    }
    if delete:
        params["kc_action"] = "delete_account"
    query = urlencode(params)
    return f"{settings.BUYER_OIDC_ISSUER}/protocol/openid-connect/{endpoint}?{query}"


def _post_token(code: str, verifier: str) -> dict[str, Any]:
    response = requests.post(
        f"{settings.BUYER_OIDC_INTERNAL_URL}/protocol/openid-connect/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": callback_url(),
            "client_id": settings.BUYER_OIDC_CLIENT_ID,
            "client_secret": settings.BUYER_OIDC_CLIENT_SECRET,
            "code_verifier": verifier,
        },
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        logger.warning("Buyer token exchange failed: HTTP %s", response.status_code)
        raise SignInError("The sign-in expired or was already used. Try again.")
    return response.json()


def _userinfo(access_token: str) -> dict[str, Any]:
    response = requests.get(
        f"{settings.BUYER_OIDC_INTERNAL_URL}/protocol/openid-connect/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=TIMEOUT,
    )
    if response.status_code != 200:
        logger.warning("Buyer userinfo failed: HTTP %s", response.status_code)
        raise SignInError("The sign-in did not finish. Try again.")
    return response.json()


def finish(session, *, code: str, state: str) -> tuple[BuyerAccount, str]:
    """Check the state, exchange the code, save the account in the session.
    Returns (account, the storefront path to go back to)."""
    flow = session.pop(SESSION_FLOW, None)
    if not flow or not state or not secrets.compare_digest(flow["state"], state):
        raise SignInError("The sign-in expired. Try again.")
    if flow.get("delete"):
        # An account deletion never signs anybody in.
        raise SignInError("The sign-in expired. Try again.")
    if not code:
        raise SignInError("The sign-in was cancelled.")
    try:
        tokens = _post_token(code, flow["verifier"])
        claims = _userinfo(tokens["access_token"])
    except (requests.RequestException, KeyError, ValueError) as exc:
        logger.warning("Buyer sign-in failed: %s", type(exc).__name__)
        raise SignInError("The sign-in service did not answer. Try again.") from exc
    if not claims.get("sub") or not claims.get("email"):
        raise SignInError("The account has no email address.")
    account, _ = BuyerAccount.objects.update_or_create(
        subject=str(claims["sub"]),
        defaults={
            "email": str(claims["email"]).strip().lower(),
            "email_verified": claims.get("email_verified") is True,
            "first_name": str(claims.get("given_name") or "")[:150],
            "last_name": str(claims.get("family_name") or "")[:150],
            "last_login_at": timezone.now(),
        },
    )
    # A new session key on sign-in: a key planted before cannot be used afterwards.
    session.cycle_key()
    session[SESSION_BUYER] = str(account.id)
    session[SESSION_ID_TOKEN] = tokens.get("id_token", "")
    return account, flow["next"]


def current_buyer(request) -> BuyerAccount | None:
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return None
    account_id = request.session.get(SESSION_BUYER)
    return BuyerAccount.objects.filter(pk=account_id).first() if account_id else None


def sign_out(session, *, store_id: str) -> str:
    """Forget the buyer here and return Keycloak's sign-out URL (it ends the Keycloak
    session too, then comes back to the store)."""
    id_token = session.pop(SESSION_ID_TOKEN, "")
    session.pop(SESSION_BUYER, None)
    session.cycle_key()
    query = {
        "client_id": settings.BUYER_OIDC_CLIENT_ID,
        "post_logout_redirect_uri": f"{settings.STOREFRONT_BASE_URL}/store/{store_id}",
    }
    if id_token:
        query["id_token_hint"] = id_token
    return f"{settings.BUYER_OIDC_ISSUER}/protocol/openid-connect/logout?{urlencode(query)}"


def finish_deletion(session, *, state: str, status: str) -> tuple[str, bool]:
    """The end of the account deletion at Keycloak: (store ID, whether Keycloak deleted
    the sign-in account). Raises SignInError for an unknown flow."""
    flow = session.get(SESSION_FLOW) or {}
    if not flow.get("delete") or not state or not secrets.compare_digest(flow["state"], state):
        raise SignInError("The account deletion expired.")
    session.pop(SESSION_FLOW, None)
    return flow["store_id"], status == "success"


def forget(session) -> None:
    """Sign the buyer out here only (the account is gone)."""
    session.pop(SESSION_ID_TOKEN, None)
    session.pop(SESSION_BUYER, None)
    session.cycle_key()
