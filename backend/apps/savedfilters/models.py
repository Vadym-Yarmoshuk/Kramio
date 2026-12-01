"""Saved filters of the panel lists (plan U3.14b)."""

import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class SavedFilter(models.Model):
    """A member's named set of list filters. Owners and admins can share one with the team."""

    objects = TenantManager()

    class List(models.TextChoices):
        ORDERS = "orders", "Orders"
        PRODUCTS = "products", "Products"
        CUSTOMERS = "customers", "Customers"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_filters"
    )
    list_name = models.CharField(max_length=20, choices=List.choices)
    name = models.CharField(max_length=80)
    # Only the filter keys the list knows (see ALLOWED_KEYS in the API), as text.
    query = models.JSONField(default=dict)
    shared = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "owner", "list_name", "name"),
                name="saved_filter_unique_name",
            )
        ]
        indexes = [models.Index(fields=("organization", "list_name"))]

    def __str__(self) -> str:
        return self.name
