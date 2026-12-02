import uuid

from django.db import models
from django.utils import timezone

from backend.apps.organizations.models import Organization


class OutboxEvent(models.Model):
    """A business event saved in the same transaction as the change that caused it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="outbox_events",
    )
    store_id = models.UUIDField(null=True, blank=True)
    aggregate_type = models.CharField(max_length=100)
    aggregate_id = models.UUIDField()
    event_type = models.CharField(max_length=150)
    event_version = models.PositiveSmallIntegerField(default=1)
    payload = models.JSONField(default=dict, blank=True)
    # Short-lived secrets (for example a one-time invitation token). Cleared as soon as
    # every handler has finished, and never part of the public event envelope.
    sensitive_payload = models.JSONField(null=True, blank=True)
    correlation_id = models.UUIDField(null=True, blank=True)
    # W3C trace context (`traceparent`) of the change that recorded the event (plan U2.5);
    # empty when tracing is off. Nullable, so workers still on the previous release can
    # write events while a deployment rolls out.
    trace_context = models.JSONField(default=dict, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    last_error = models.TextField(blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=("next_attempt_at", "created_at"),
                condition=models.Q(published_at__isnull=True),
                name="outbox_unpublished_idx",
            ),
            models.Index(fields=("created_at",), name="outbox_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} {self.aggregate_id}"

    def envelope(self):
        return {
            "event_id": str(self.id),
            "event_type": self.event_type,
            "event_version": self.event_version,
            "organization_id": str(self.organization_id) if self.organization_id else None,
            "store_id": str(self.store_id) if self.store_id else None,
            "aggregate_id": str(self.aggregate_id),
            "occurred_at": self.created_at.isoformat(),
            "correlation_id": str(self.correlation_id) if self.correlation_id else None,
            "payload": self.payload,
        }


class EventDelivery(models.Model):
    """Consumer-side record: makes handlers idempotent and keeps failed deliveries visible."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending retry"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Failed (retries exhausted)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.ForeignKey(OutboxEvent, on_delete=models.CASCADE, related_name="deliveries")
    handler = models.CharField(max_length=150)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("event", "handler"), name="event_delivery_unique")
        ]
        indexes = [models.Index(fields=("status", "updated_at"))]

    def __str__(self) -> str:
        return f"{self.handler} for {self.event_id}: {self.status}"
