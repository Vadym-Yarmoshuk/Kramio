from django.core.management.base import BaseCommand, CommandError

from backend.apps.accounts.models import User
from backend.apps.demo.keycloak import KeycloakError
from backend.apps.demo.services import reset_demo


class Command(BaseCommand):
    help = (
        "Create (or replace) the demo organization: a coffee roastery with products, "
        "images, stock, customers and orders, and the demo account in Keycloak."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--owner",
            help="Give the demo organization to this existing user instead of the demo account.",
        )
        parser.add_argument(
            "--no-keycloak",
            action="store_true",
            help="Do not create the Keycloak account (the demo user then cannot sign in).",
        )

    def handle(self, *args, **options):
        owner = None
        if options["owner"]:
            owner = User.objects.filter(email__iexact=options["owner"]).first()
            if owner is None:
                raise CommandError("No user with this email. Sign in once first.")
        try:
            organization = reset_demo(owner=owner, with_keycloak=not options["no_keycloak"])
        except KeycloakError as exc:
            raise CommandError(f"{exc} Use --no-keycloak to skip the account.") from exc
        self.stdout.write(self.style.SUCCESS(f"Demo organization ready: {organization.name}"))
