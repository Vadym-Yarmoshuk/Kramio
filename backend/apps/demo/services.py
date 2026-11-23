"""Demo account and nightly reset."""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils import timezone

from backend.apps.accounts.models import User
from backend.apps.demo import keycloak
from backend.apps.demo.seed import demo_slug, remove_organization, seed
from backend.apps.identity.models import ExternalIdentity
from backend.apps.organizations.models import Membership, Organization

logger = logging.getLogger(__name__)


def demo_account(*, with_keycloak: bool = True) -> User:
    """The demo user in Keycloak (password reset to DEMO_PASSWORD) linked to a local user."""
    email = settings.DEMO_EMAIL.lower()
    if not with_keycloak:
        user, _ = User.objects.get_or_create(
            email=email, defaults={"display_name": "Demo merchant", "email_verified": True}
        )
        return user
    subject = keycloak.ensure_user(email, settings.DEMO_PASSWORD, "Demo", "Merchant")
    with transaction.atomic():
        identity = (
            ExternalIdentity.objects.select_related("user")
            .filter(issuer=settings.KEYCLOAK_ISSUER, subject=subject)
            .first()
        )
        if identity is not None:
            return identity.user
        user, _ = User.objects.get_or_create(
            email=email, defaults={"display_name": "Demo merchant", "email_verified": True}
        )
        user.groups.add(Group.objects.get_or_create(name="User")[0])
        ExternalIdentity.objects.create(
            user=user,
            provider=ExternalIdentity.Provider.KEYCLOAK,
            issuer=settings.KEYCLOAK_ISSUER,
            subject=subject,
            email_at_login=email,
            email_verified_at_login=True,
            provider_username=email,
            last_login_at=timezone.now(),
        )
        return user


def _demo_organizations(owner: User, *, include_owned: bool):
    """The demo organization, plus (for the demo account) every organization it created."""
    organizations = Organization.objects.filter(slug=demo_slug())
    if include_owned:
        owned = Membership.objects.filter(user=owner, role=Membership.Role.OWNER).values(
            "organization_id"
        )
        others = Membership.objects.exclude(user=owner).values("organization_id")
        organizations = organizations | Organization.objects.filter(pk__in=owned).exclude(
            pk__in=others
        )
    return list(organizations.distinct())


def reset_demo(*, owner: User | None = None, with_keycloak: bool = True) -> Organization:
    """Remove the demo data and create it again.

    `owner` (an existing user, e.g. a developer) gets the demo organization instead of
    the demo account; then only the demo organization is replaced.
    """
    demo_user = owner is None
    owner = owner or demo_account(with_keycloak=with_keycloak)
    for organization in _demo_organizations(owner, include_owned=demo_user):
        files = remove_organization(organization)
        logger.info("Demo reset: removed %s (%s files)", organization.slug, files)
    with transaction.atomic():
        organization = seed(owner, slug=demo_slug())
    logger.info("Demo reset: created %s", organization.slug)
    return organization
