import uuid

from django.db import models

from backend.apps.orders.models import Order
from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Payment(models.Model):
    objects = TenantManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=50)
    provider_reference = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    paid_at = models.DateTimeField(null=True, blank=True)
    marked_paid_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="payment_amount_nonnegative"
            ),
            # One open payment per order; a new attempt needs the old one closed first.
            models.UniqueConstraint(
                fields=("order",),
                condition=models.Q(status="pending"),
                name="payment_one_pending_per_order",
            ),
        ]
        indexes = [models.Index(fields=("organization", "status", "created_at"))]


class CheckoutSettings(models.Model):
    """Per-store checkout rules. Created with defaults from checkout/config.py on first use."""

    store = models.OneToOneField(
        "stores.Store", on_delete=models.CASCADE, related_name="checkout_settings"
    )
    vat_rate_percent = models.DecimalField(max_digits=5, decimal_places=2)
    # ISO 3166-1 alpha-2 codes the store ships physical goods to.
    shipping_countries = models.JSONField(default=list)
    bank_transfer_enabled = models.BooleanField(default=True)
    bank_recipient = models.CharField(max_length=255, blank=True)
    bank_account = models.CharField(max_length=64, blank=True)
    bank_transfer_due_days = models.PositiveSmallIntegerField(default=7)
    terms_url = models.URLField(blank=True)
    terms_version = models.CharField(max_length=50, blank=True)
    withdrawal_days = models.PositiveSmallIntegerField(default=14)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(vat_rate_percent__gte=0, vat_rate_percent__lt=100),
                name="checkout_vat_rate_range",
            )
        ]

    @property
    def bank_transfer_available(self):
        return self.bank_transfer_enabled and bool(self.bank_account.strip())


class ShippingMethod(models.Model):
    """A delivery option of one store. Prices are gross, in the store currency."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="shipping_methods"
    )
    code = models.SlugField(max_length=50)
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    free_from = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "name")
        constraints = [
            models.UniqueConstraint(fields=("store", "code"), name="shipping_method_unique_code"),
            models.CheckConstraint(
                condition=models.Q(price__gte=0), name="shipping_method_price_nonnegative"
            ),
        ]
