import uuid

from django.db import models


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
    # A registered carrier and one of its services (docs/extensions.md); empty: no
    # integration, the merchant types the tracking number.
    carrier = models.CharField(max_length=50, blank=True)
    service = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ("position", "name")
        constraints = [
            models.UniqueConstraint(fields=("store", "code"), name="shipping_method_unique_code"),
            models.CheckConstraint(
                condition=models.Q(price__gte=0), name="shipping_method_price_nonnegative"
            ),
        ]
