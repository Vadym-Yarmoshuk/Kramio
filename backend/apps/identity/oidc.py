from datetime import UTC, datetime

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import SuspiciousOperation
from django.db import IntegrityError, transaction
from django.utils import timezone
from mozilla_django_oidc.auth import OIDCAuthenticationBackend

from backend.apps.accounts.models import User
from backend.apps.identity.models import ExternalIdentity


class KeycloakOIDCBackend(OIDCAuthenticationBackend):
    """Keycloak OIDC client with strict token and local-identity mapping."""

    def verify_token(self, token, **kwargs):
        claims = super().verify_token(token, **kwargs)
        if claims.get("iss") != settings.KEYCLOAK_ISSUER:
            raise SuspiciousOperation("OIDC issuer mismatch")

        audience = claims.get("aud")
        audiences = audience if isinstance(audience, list) else [audience]
        if settings.OIDC_RP_CLIENT_ID not in audiences:
            raise SuspiciousOperation("OIDC audience mismatch")

        authorized_party = claims.get("azp")
        if len(audiences) > 1 and authorized_party != settings.OIDC_RP_CLIENT_ID:
            raise SuspiciousOperation("OIDC authorized party mismatch")
        if authorized_party and authorized_party != settings.OIDC_RP_CLIENT_ID:
            raise SuspiciousOperation("OIDC authorized party mismatch")

        subject = claims.get("sub")
        issued_at = claims.get("iat")
        expires_at = claims.get("exp")
        if not subject or not isinstance(issued_at, (int, float)):
            raise SuspiciousOperation("OIDC token is missing required claims")
        if not isinstance(expires_at, (int, float)):
            raise SuspiciousOperation("OIDC token has no expiry")
        now = datetime.now(UTC).timestamp()
        if expires_at <= now:
            raise SuspiciousOperation("OIDC token has expired")
        if issued_at > now + 60:
            raise SuspiciousOperation("OIDC token issued in the future")

        return claims

    def get_userinfo(self, access_token, id_token, payload):
        userinfo = super().get_userinfo(access_token, id_token, payload)
        if userinfo.get("sub") != payload.get("sub"):
            raise SuspiciousOperation("OIDC UserInfo subject mismatch")
        userinfo["iss"] = payload["iss"]
        return userinfo

    def verify_claims(self, claims):
        return (
            super().verify_claims(claims)
            and bool(claims.get("sub"))
            and claims.get("email_verified") is True
        )

    def filter_users_by_claims(self, claims):
        subject = claims.get("sub")
        issuer = claims.get("iss")
        if not subject or not issuer:
            return User.objects.none()

        identity = (
            ExternalIdentity.objects.select_related("user")
            .filter(issuer=issuer, subject=subject)
            .first()
        )
        if identity is None:
            return User.objects.none()
        if not identity.user.is_active:
            raise SuspiciousOperation("The local user account is inactive")
        return User.objects.filter(pk=identity.user_id, is_active=True)

    def create_user(self, claims):
        issuer = claims["iss"]
        subject = claims["sub"]
        try:
            with transaction.atomic():
                existing = (
                    ExternalIdentity.objects.select_related("user")
                    .filter(issuer=issuer, subject=subject)
                    .first()
                )
                if existing:
                    if not existing.user.is_active:
                        raise SuspiciousOperation("The local user account is inactive")
                    return existing.user

                email = claims["email"].strip().lower()
                if User.objects.filter(email__iexact=email).exists():
                    raise SuspiciousOperation(
                        "An account with this email already exists; "
                        "explicit account linking is required"
                    )

                display_name = claims.get("name") or " ".join(
                    part for part in (claims.get("given_name"), claims.get("family_name")) if part
                )
                user = User.objects.create_user(
                    email=email,
                    display_name=display_name[:255],
                    email_verified=True,
                )
                user.groups.add(Group.objects.get_or_create(name="User")[0])
                ExternalIdentity.objects.create(
                    user=user,
                    provider=ExternalIdentity.Provider.KEYCLOAK,
                    issuer=issuer,
                    subject=subject,
                    email_at_login=email,
                    email_verified_at_login=True,
                    provider_username=claims.get("preferred_username", "")[:255],
                    last_login_at=timezone.now(),
                )
                return user
        except IntegrityError:
            existing = (
                ExternalIdentity.objects.select_related("user")
                .filter(issuer=issuer, subject=subject)
                .first()
            )
            if existing and existing.user.is_active:
                return existing.user
            raise SuspiciousOperation(
                "The account could not be provisioned safely; "
                "explicit account linking may be required"
            ) from None

    def update_user(self, user, claims):
        ExternalIdentity.objects.filter(issuer=claims["iss"], subject=claims["sub"]).update(
            last_login_at=timezone.now(),
            email_at_login=claims.get("email", "")[:254],
            email_verified_at_login=claims.get("email_verified") is True,
            provider_username=claims.get("preferred_username", "")[:255],
        )
        return user
