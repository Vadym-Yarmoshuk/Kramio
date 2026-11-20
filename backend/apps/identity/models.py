import uuid

from django.conf import settings
from django.db import models


class ExternalIdentity(models.Model):
    class Provider(models.TextChoices):
        KEYCLOAK = "keycloak", "Keycloak"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="external_identities",
    )
    provider = models.CharField(max_length=30, choices=Provider.choices)
    issuer = models.URLField(max_length=500)
    subject = models.CharField(max_length=255)
    email_at_login = models.EmailField(blank=True)
    email_verified_at_login = models.BooleanField(default=False)
    provider_username = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("issuer", "subject"), name="identity_unique_issuer_subject"
            ),
        ]
        indexes = [models.Index(fields=("user", "provider"))]

    def __str__(self) -> str:
        return f"{self.provider}:{self.subject}"
