"""Creating, checking and revoking organization API keys."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from backend.apps.accounts.models import User
from backend.apps.integrations.models import ApiKey
from backend.apps.organizations.models import Membership, Organization

PREFIX = "kramio_"
# Roles a key can have. Owner and Admin manage members and keys, so a key never has them.
KEY_ROLES = (
    Membership.Role.MANAGER,
    Membership.Role.SALES,
    Membership.Role.WAREHOUSE,
    Membership.Role.ACCOUNTANT,
    Membership.Role.VIEWER,
)
KEY_ROLE_CHOICES = tuple((role.value, role.label) for role in KEY_ROLES)
KEY_STATUS_CHOICES = (("active", "Active"), ("expired", "Expired"), ("revoked", "Revoked"))
LAST_USED_PRECISION = timedelta(minutes=1)


def _hash(token: str) -> str:
    # The secret has 240 random bits, so a fast hash is enough (no password stretching).
    return hashlib.sha256(token.encode()).hexdigest()


def create_key(organization, *, name: str, role: str, expires_at, created_by) -> tuple[ApiKey, str]:
    """A new key and its token. The token is returned once and never stored."""
    if role not in KEY_ROLES:
        raise ValueError(role)
    prefix = secrets.token_hex(5)
    token = f"{PREFIX}{prefix}_{secrets.token_urlsafe(30)}"
    with transaction.atomic():
        user = User.objects.create_user(
            email=f"api-key-{prefix}@api-keys.invalid",
            display_name=f"API key: {name}"[:255],
            is_service_account=True,
        )
        membership = Membership.objects.create(
            organization=organization,
            user=user,
            role=role,
            status=Membership.Status.ACTIVE,
            joined_at=timezone.now(),
        )
        key = ApiKey.objects.create(
            organization=organization,
            membership=membership,
            name=name,
            prefix=prefix,
            key_hash=_hash(token),
            created_by=created_by,
            expires_at=expires_at,
        )
    return key, token


def revoke_key(key: ApiKey) -> None:
    with transaction.atomic():
        key = ApiKey.objects.select_for_update().get(pk=key.pk)
        if key.revoked_at is None:
            key.revoked_at = timezone.now()
            key.save(update_fields=("revoked_at",))
        Membership.objects.filter(pk=key.membership_id).update(status=Membership.Status.SUSPENDED)


def find_key(token: str) -> ApiKey | None:
    """The valid key for `token`, or None (unknown, wrong secret, revoked, expired)."""
    if not token.startswith(PREFIX):
        return None
    prefix, _, secret = token.removeprefix(PREFIX).partition("_")
    if not prefix or not secret:
        return None
    key = (
        ApiKey.objects.select_related("membership__organization", "membership__user")
        .filter(prefix=prefix)
        .first()
    )
    if key is None or not hmac.compare_digest(key.key_hash, _hash(token)):
        return None
    membership = key.membership
    now = timezone.now()
    if (
        key.revoked_at is not None
        or (key.expires_at is not None and key.expires_at <= now)
        or membership.status != Membership.Status.ACTIVE
        or membership.organization.status != Organization.Status.ACTIVE
        or not membership.user.is_active
    ):
        return None
    if key.last_used_at is None or now - key.last_used_at > LAST_USED_PRECISION:
        ApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
        key.last_used_at = now
    return key
