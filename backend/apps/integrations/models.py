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
