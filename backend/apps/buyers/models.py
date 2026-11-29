import uuid

from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class BuyerAccount(models.Model):
    """A storefront buyer, signed in through the buyer realm in Keycloak.

    Not a Django user: buyers never reach the merchant panel. One account works in every
    store of the platform; each store sees only its own orders (orders keep the link).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # The `sub` claim of the buyer realm: stable even when the email changes.
    subject = models.CharField(max_length=255, unique=True)
    email = models.EmailField()
    email_verified = models.BooleanField(default=False)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=("email",))]

    def __str__(self) -> str:
        return self.email


class BuyerAddress(models.Model):
    """An address the buyer saved, kept per organization: each store's owner has its own
    customers, so a shop never sees addresses saved in another organization's shops."""

    objects = TenantManager()
    MAX_PER_ORGANIZATION = 20

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = models.ForeignKey(BuyerAccount, on_delete=models.CASCADE, related_name="addresses")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    company = models.CharField(max_length=255, blank=True)
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=150)
    region = models.CharField(max_length=150, blank=True)
    postal_code = models.CharField(max_length=32)
    country_code = models.CharField(max_length=2)
    phone = models.CharField(max_length=40, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    FIELDS = (
        "first_name",
        "last_name",
        "company",
        "line1",
        "line2",
        "city",
        "region",
        "postal_code",
        "country_code",
        "phone",
    )

    class Meta:
        ordering = ("-is_default", "-updated_at")

    def __str__(self) -> str:
        return f"{self.line1}, {self.city}"
