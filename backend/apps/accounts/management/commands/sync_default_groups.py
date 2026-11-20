from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the platform's default Django groups idempotently."

    def handle(self, *args, **options):
        for name in ("Root", "Admin", "User"):
            _, created = Group.objects.get_or_create(name=name)
            action = "Created" if created else "Exists"
            self.stdout.write(f"{action}: {name}")
