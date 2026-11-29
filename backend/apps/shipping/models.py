import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class Shipment(models.Model):
    """A parcel of an order, sent with a carrier (or by hand: carrier "manual")."""

    objects = TenantManager()

    class Status(models.TextChoices):
        # The carrier call is in progress; turns into created or failed.
        PENDING = "pending", "Being created"
        FAILED = "failed", "Not created"
        CREATED = "created", "Label ready"
        IN_TRANSIT = "in_transit", "In transit"
        READY_FOR_PICKUP = "ready_for_pickup", "Ready for pickup"
        DELIVERED = "delivered", "Delivered"
        RETURNED = "returned", "Returned to sender"
        CANCELLED = "cancelled", "Cancelled"

    # No more tracking for these.
    FINAL = (Status.FAILED, Status.DELIVERED, Status.RETURNED, Status.CANCELLED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="shipments")
    carrier = models.CharField(max_length=50)
    service = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    # The carrier's shipment ID; webhooks find the shipment by it.
    reference = models.CharField(max_length=255, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    tracking_url = models.URLField(max_length=500, blank=True)
    parcel = models.CharField(max_length=50, blank=True)
    # Snapshot of the order's pickup point (id, name, address).
    pickup_point = models.JSONField(default=dict, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Last time tracking was read from the carrier (polling).
    checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("carrier", "reference"),
                condition=~models.Q(reference=""),
                name="shipment_unique_carrier_reference",
            )
        ]
        indexes = [models.Index(fields=("status", "checked_at"))]

    def __str__(self) -> str:
        return f"{self.carrier} {self.tracking_number or self.id} ({self.status})"


class ShipmentEvent(models.Model):
    """One tracking update, stored once per carrier event ID."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="events")
    event_id = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Shipment.Status.choices)
    description = models.CharField(max_length=255, blank=True)
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("occurred_at", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=("shipment", "event_id"), name="shipment_event_unique_id"
            )
        ]
