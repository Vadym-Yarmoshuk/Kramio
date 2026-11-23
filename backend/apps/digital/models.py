"""Digital delivery: files of digital products, what each buyer may download, and a log.

Files live in the private object storage bucket. Buyers never get a storage URL: the
backend streams the file after it checks a short-lived signed link, the download limit,
the access period and the order's payment status.
"""

import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class DigitalAsset(models.Model):
    """A file that buyers of a digital product receive. Replacing the file keeps the
    asset and increases `version`, so existing buyers get the new version."""

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="digital_assets"
    )
    name = models.CharField(max_length=255)
    # Current file.
    storage_key = models.CharField(max_length=1024, unique=True)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    version = models.PositiveIntegerField(default=1)
    # Delivery policy, copied to each delivery when it is granted. Empty = no limit.
    download_limit = models.PositiveIntegerField(null=True, blank=True, default=5)
    access_days = models.PositiveIntegerField(null=True, blank=True, default=30)
    # Archived assets are not granted to new orders; existing deliveries keep working.
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("organization", "product", "is_active"))]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(download_limit__isnull=True) | models.Q(download_limit__gt=0),
                name="digital_asset_download_limit_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(access_days__isnull=True) | models.Q(access_days__gt=0),
                name="digital_asset_access_days_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"


class DigitalDelivery(models.Model):
    """The right of one order line to download one asset."""

    objects = TenantManager()

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        REVOKED = "revoked", "Revoked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    order = models.ForeignKey(
        "orders.Order", on_delete=models.CASCADE, related_name="digital_deliveries"
    )
    order_item = models.ForeignKey(
        "orders.OrderItem", on_delete=models.CASCADE, related_name="digital_deliveries"
    )
    asset = models.ForeignKey(DigitalAsset, on_delete=models.PROTECT, related_name="deliveries")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    revoked_reason = models.CharField(max_length=255, blank=True)
    # Policy snapshot: later changes to the asset do not change what was sold.
    download_limit = models.PositiveIntegerField(null=True, blank=True)
    downloads_used = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("organization", "order"))]
        constraints = [
            # Granting twice (a repeated order.paid event) cannot create a second delivery.
            models.UniqueConstraint(
                fields=("order_item", "asset"), name="digital_delivery_unique_item_asset"
            ),
            models.CheckConstraint(
                condition=models.Q(download_limit__isnull=True)
                | models.Q(downloads_used__lte=models.F("download_limit")),
                name="digital_delivery_within_limit",
            ),
        ]

    @property
    def downloads_left(self) -> int | None:
        if self.download_limit is None:
            return None
        return max(self.download_limit - self.downloads_used, 0)


class DownloadRecord(models.Model):
    """One served download, for the merchant's audit history."""

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    delivery = models.ForeignKey(
        DigitalDelivery, on_delete=models.CASCADE, related_name="downloads"
    )
    asset_version = models.PositiveIntegerField()
    # Shortened to a network (IPv4 /24, IPv6 /48): enough to spot sharing, less personal data.
    ip_network = models.CharField(max_length=64, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("delivery", "created_at"))]
