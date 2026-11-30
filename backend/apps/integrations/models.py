import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from backend.apps.organizations.models import Membership, Organization
from backend.apps.tenancy.querysets import TenantManager


class ApiKey(models.Model):
    """An organization's key for integrations (ERP, wholesaler).

    The key acts as a technical member with one role (never Owner or Admin): requests
    signed with it pass the same role checks and tenant isolation as the panel. Only a
    SHA-256 hash of the key is stored; the key itself is shown once."""

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="api_keys"
    )
    membership = models.OneToOneField(Membership, on_delete=models.PROTECT, related_name="api_key")
    name = models.CharField(max_length=100)
    # The public part of the key ("kramio_<prefix>_<secret>"), used to find it.
    prefix = models.CharField(max_length=16, unique=True)
    key_hash = models.CharField(max_length=64)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=("organization", "-created_at"))]

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix})"

    @property
    def role(self) -> str:
        return self.membership.role

    @property
    def status(self) -> str:
        if self.revoked_at:
            return "revoked"
        if self.expires_at and self.expires_at <= timezone.now():
            return "expired"
        return "active"

    @property
    def tenant_membership(self) -> Membership:
        """The membership a request signed with this key acts as (see tenancy.context)."""
        return self.membership


class WebhookEndpoint(models.Model):
    """A URL that receives signed POST requests for the chosen events (plan U2.11)."""

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="webhook_endpoints"
    )
    url = models.URLField(max_length=500)
    description = models.CharField(max_length=200, blank=True)
    # Event types from integrations.webhooks.EVENT_TYPES.
    events = models.JSONField(default=list)
    # Signs every request (HMAC-SHA256). Shown once when it is created or rotated.
    secret = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    # Set at the first failed attempt after a success; the endpoint is switched off when
    # its requests keep failing for WEBHOOK_DISABLE_AFTER_DAYS.
    failing_since = models.DateTimeField(null=True, blank=True)
    disabled_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=("organization", "is_active"))]

    def __str__(self) -> str:
        return self.url


class WebhookDelivery(models.Model):
    """One event for one endpoint, with every attempt to send it."""

    objects = TenantManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="webhook_deliveries"
    )
    endpoint = models.ForeignKey(
        WebhookEndpoint, on_delete=models.CASCADE, related_name="deliveries"
    )
    event_id = models.UUIDField()
    event_type = models.CharField(max_length=150)
    # The request body (the envelope with the object's snapshot), the same on every attempt.
    payload = models.JSONField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    response_status = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    # [{"at", "status", "error", "ms"}] for each attempt.
    history = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("endpoint", "event_id"), name="webhook_delivery_once_per_endpoint"
            )
        ]
        indexes = [
            models.Index(
                fields=("next_attempt_at",),
                condition=models.Q(status="pending"),
                name="webhook_delivery_due_idx",
            ),
            models.Index(fields=("endpoint", "-created_at")),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} → {self.endpoint_id} ({self.status})"
