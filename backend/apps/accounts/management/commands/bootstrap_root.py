from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from backend.apps.accounts.models import User
from backend.apps.identity.models import ExternalIdentity


class Command(BaseCommand):
    help = "Promote an existing Keycloak-linked application user to platform owner."

    def add_arguments(self, parser):
        parser.add_argument("--issuer", required=True)
        parser.add_argument("--subject", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        issuer = options["issuer"].strip()
        subject = options["subject"].strip()

        if issuer != settings.KEYCLOAK_ISSUER:
            raise CommandError("The issuer must match the configured Keycloak issuer.")

        try:
            identity = ExternalIdentity.objects.select_related("user").get(
                provider=ExternalIdentity.Provider.KEYCLOAK,
                issuer=issuer,
                subject=subject,
            )
        except ExternalIdentity.DoesNotExist as error:
            raise CommandError(
                "No local application user is linked to this Keycloak identity. "
                "Sign in once through the application before bootstrapping Root."
            ) from error

        user: User = identity.user
        if not user.is_active:
            raise CommandError("Cannot promote an inactive application user.")
        if not identity.email_verified_at_login or not user.email_verified:
            raise CommandError("The linked Keycloak identity must have a verified email.")

        other_superuser = User.objects.filter(is_superuser=True).exclude(pk=user.pk).exists()
        if other_superuser:
            raise CommandError("Another superuser already exists; refusing to promote this user.")

        root_group, _ = Group.objects.get_or_create(name="Root")
        user.is_staff = True
        user.is_superuser = True
        update_fields = ["is_staff", "is_superuser"]
        if user.has_usable_password():
            user.set_unusable_password()
            update_fields.append("password")
        user.save(update_fields=update_fields)
        user.groups.add(root_group)

        self.stdout.write(self.style.SUCCESS("The Keycloak-linked account is now platform Root."))
