import uuid

from django.db import models
from django.db.models.functions import Upper

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class DiscountCode(models.Model):
    """A code a buyer enters at checkout. One code per order.

    Uses are the store's orders with this code that are not cancelled, so an unpaid order
    that expires gives its use back. Orders keep a snapshot of the code and the amount.
    """

    objects = TenantManager()

    class Kind(models.TextChoices):
        PERCENT = "percent", "Percent of the items"
        AMOUNT = "amount", "Fixed amount off the items"
        FREE_SHIPPING = "free_shipping", "Free shipping"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="discount_codes"
    )
    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="discount_codes"
    )
    # Stored in upper case; buyers may type it in any case.
    code = models.CharField(max_length=40)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # Percent (0-100) for PERCENT, an amount in the store currency for AMOUNT, 0 otherwise.
    value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    min_items_total = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    usage_limit_per_customer = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint("store", Upper("code"), name="discount_code_unique_per_store"),
            models.CheckConstraint(
                condition=models.Q(value__gte=0), name="discount_code_value_nonnegative"
            ),
            models.CheckConstraint(
                condition=~models.Q(kind="percent") | models.Q(value__gt=0, value__lte=100),
                name="discount_code_percent_range",
            ),
            models.CheckConstraint(
                condition=~models.Q(kind="amount") | models.Q(value__gt=0),
                name="discount_code_amount_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(starts_at__isnull=True)
                | models.Q(ends_at__isnull=True)
                | models.Q(ends_at__gt=models.F("starts_at")),
                name="discount_code_dates_in_order",
            ),
        ]

    def __str__(self):
        return self.code
