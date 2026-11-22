import uuid

from django.conf import settings
from django.db import models

from backend.apps.orders.models import Order
from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Payment(models.Model):
    """One attempt to collect an order's amount with one provider.

    The table keeps its historical name: the model moved here from the checkout app.
    """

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
    # Hosted payment page of the provider, if any (shown as a "Pay now" link).
    redirect_url = models.URLField(max_length=2000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    paid_at = models.DateTimeField(null=True, blank=True)
    marked_paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "checkout_payment"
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
        indexes = [
            models.Index(
                fields=("organization", "status", "created_at"),
                name="checkout_pa_organiz_1f7f63_idx",
            ),
            models.Index(
                fields=("provider", "provider_reference"), name="payment_provider_ref_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.amount} {self.currency} ({self.status})"


class PaymentEvent(models.Model):
    """A provider notification (webhook), stored once per provider event ID.

    The unique (provider, event_id) pair makes webhook processing idempotent: providers
    retry deliveries, and a repeated event must never record a payment twice.
    """

    objects = TenantManager()

    class Outcome(models.TextChoices):
        APPLIED = "applied", "Applied"
        IGNORED = "ignored", "Ignored (nothing to change)"
        REJECTED = "rejected", "Rejected (amount or currency mismatch)"
        NEEDS_REVIEW = "needs_review", "Needs review (paid after cancellation)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, null=True, related_name="events")
    provider = models.CharField(max_length=50)
    event_id = models.CharField(max_length=255)
    event_type = models.CharField(max_length=100)
    outcome = models.CharField(max_length=20, choices=Outcome.choices)
    payload = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("provider", "event_id"), name="payment_event_unique_per_provider"
            )
        ]
        indexes = [models.Index(fields=("outcome", "received_at"))]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_id} {self.event_type} ({self.outcome})"


class Refund(models.Model):
    """Money returned to the buyer, fully or in part, for one paid payment."""

    objects = TenantManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    reason = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    provider_reference = models.CharField(max_length=255, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="refund_amount_positive")
        ]
        indexes = [models.Index(fields=("payment", "status"))]

    def __str__(self) -> str:
        return f"Refund {self.amount} {self.currency} ({self.status})"
