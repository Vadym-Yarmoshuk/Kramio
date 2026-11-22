import uuid

from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Store(models.Model):
    objects = TenantManager()

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="stores",
    )
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100)
    default_currency = models.CharField(max_length=3, default="PLN")
    default_locale = models.CharField(max_length=10, default="pl-PL")
    timezone = models.CharField(max_length=50, default="Europe/Warsaw")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DRAFT)
    # Storefront branding.
    tagline = models.CharField(max_length=255, blank=True)
    primary_color = models.CharField(max_length=7, blank=True)  # "#RRGGBB" or empty
    logo_storage_key = models.CharField(max_length=1024, blank=True)
    logo_content_type = models.CharField(max_length=100, blank=True)
    logo_size_bytes = models.PositiveBigIntegerField(default=0)
    logo_updated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "slug"),
                name="store_unique_org_slug",
            ),
        ]
        indexes = [models.Index(fields=("organization", "status"))]

    def __str__(self) -> str:
        return f"{self.name} ({self.organization})"
