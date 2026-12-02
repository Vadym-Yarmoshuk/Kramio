import uuid

from django.db import models

from backend.apps.catalog.models import ProductVariant
from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Warehouse(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="warehouses"
    )
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100)
    # Plan U3.6: orders reserve stock from sellable warehouses, lowest priority number
    # first. A warehouse that does not sell (returns, repairs) keeps its stock out of
    # reservations and out of the storefront's availability.
    priority = models.PositiveSmallIntegerField(default=100)
    sellable = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "slug"), name="warehouse_unique_org_slug"
            )
        ]


class StockItem(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    warehouse = models.ForeignKey(Warehouse, on_delete=models.CASCADE, related_name="stock_items")
    variant = models.ForeignKey(
        ProductVariant, on_delete=models.CASCADE, related_name="stock_items"
    )
    quantity = models.IntegerField(default=0)
    reserved_quantity = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("warehouse", "variant"), name="stock_unique_warehouse_variant"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0), name="stock_quantity_nonnegative"
            ),
            models.CheckConstraint(
                condition=models.Q(reserved_quantity__lte=models.F("quantity")),
                name="stock_reserved_lte_quantity",
            ),
        ]


class StockMovement(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    stock_item = models.ForeignKey(StockItem, on_delete=models.PROTECT, related_name="movements")
    delta = models.IntegerField()
    reason = models.CharField(max_length=255)
    created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
