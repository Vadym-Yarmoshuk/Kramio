"""Minimal Keycloak admin REST client for the demo account (no extra dependencies)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from django.conf import settings


class KeycloakError(Exception):
    pass


def _realm() -> str:
    return settings.KEYCLOAK_ISSUER.rstrip("/").rsplit("/realms/", 1)[1]


def _request(method: str, path: str, token: str | None = None, body: Any = None, form=None):
    url = f"{settings.KEYCLOAK_INTERNAL_URL.rstrip('/')}{path}"
    headers = {}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - fixed URL
            raw = response.read()
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raise KeycloakError(f"Keycloak {method} {path}: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise KeycloakError(f"Keycloak is not reachable: {exc.reason}") from exc


def admin_token() -> str:
    username = os.getenv("KEYCLOAK_ADMIN", "")
    password = os.getenv("KEYCLOAK_ADMIN_PASSWORD", "")
    if not username or not password:
        raise KeycloakError("Set KEYCLOAK_ADMIN and KEYCLOAK_ADMIN_PASSWORD for the backend.")
    _, data = _request(
        "POST",
        "/realms/master/protocol/openid-connect/token",
        form={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": username,
            "password": password,
        },
    )
    return data["access_token"]


def ensure_user(email: str, password: str, first_name: str, last_name: str) -> str:
    """Create the user or reset it (password, name, no required actions). Returns its ID."""
    token = admin_token()
    realm = _realm()
    query = urllib.parse.urlencode({"email": email, "exact": "true"})
    _, found = _request("GET", f"/admin/realms/{realm}/users?{query}", token)
    profile = {
        "username": email,
        "email": email,
        "emailVerified": True,
        "enabled": True,
        "firstName": first_name,
        "lastName": last_name,
        "requiredActions": [],
    }
    if found:
        user_id = found[0]["id"]
        _request("PUT", f"/admin/realms/{realm}/users/{user_id}", token, body=profile)
    else:
        _request("POST", f"/admin/realms/{realm}/users", token, body=profile)
        _, found = _request("GET", f"/admin/realms/{realm}/users?{query}", token)
        user_id = found[0]["id"]
    _request(
        "PUT",
        f"/admin/realms/{realm}/users/{user_id}/reset-password",
        token,
        body={"type": "password", "value": password, "temporary": False},
    )
    return user_id
