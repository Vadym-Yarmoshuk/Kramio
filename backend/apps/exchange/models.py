import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Transfer(models.Model):
    """One applied CSV import or one export: who, when, what and how many rows.

    Order exports carry buyers' personal data, so every export is kept here for the
    organization's owners and admins."""

    objects = TenantManager()

    class Kind(models.TextChoices):
        PRODUCTS = "products", "Products"
        STOCK = "stock", "Stock"
        ORDERS = "orders", "Orders"

    class Direction(models.TextChoices):
        IMPORT = "import", "Import"
        EXPORT = "export", "Export"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="transfers"
    )
    store = models.ForeignKey(
        "stores.Store", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    direction = models.CharField(max_length=10, choices=Direction.choices)
    filename = models.CharField(max_length=255, blank=True)
    # Export filters (status, dates) or import totals (created, updated).
    details = models.JSONField(default=dict, blank=True)
    rows = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=("organization", "-created_at"))]

    def __str__(self) -> str:
        return f"{self.direction} {self.kind} ({self.rows})"
