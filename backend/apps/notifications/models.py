"""Notifications in the merchant panel (plan U3.16): one row per recipient."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Notification(models.Model):
    objects = TenantManager()

    class Kind(models.TextChoices):
        ORDER_PLACED = "order.placed", "New order"
        PAYMENT_FAILED = "payment.failed", "Payment failed"
        PAYMENT_NEEDS_REVIEW = "payment.needs_review", "Payment needs review"
        PAYMENT_REFUNDED = "payment.refunded", "Refund"
        STOCK_LOW = "stock.low", "Low stock"
        ORDER_EXPIRED = "order.expired", "Panel order expired"
        REVIEW_SUBMITTED = "review.submitted", "Review to approve"
        WEBHOOK_DISABLED = "webhook.disabled", "Webhook endpoint switched off"
        DOMAIN_VERIFIED = "domain.verified", "Store domain active"
        DOMAIN_FAILED = "domain.failed", "Store domain checks stopped"
        DOMAIN_LOST = "domain.lost", "Store domain stopped pointing to the platform"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=40, choices=Kind.choices)
    # Values for the panel's text (order number, SKU, amount...), never personal data.
    params = models.JSONField(default=dict)
    link = models.CharField(max_length=300, blank=True)
    # The outbox event behind it: a repeated event creates no second notification.
    event_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("event_id", "user"),
                condition=Q(event_id__isnull=False),
                name="notification_once_per_event",
            )
        ]
        indexes = [models.Index(fields=("organization", "user", "read_at"))]

    def __str__(self) -> str:
        return f"{self.kind} for {self.user_id}"
