import uuid

from django.db import models
from django.db.models import Q

from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.querysets import TenantManager


class StoreDomain(models.Model):
    """Plan U3.12: the store's own domain name (one per store).

    The storefront answers on the domain only when its status is `verified`: the TXT
    record proves that the merchant controls the name, and its addresses point at the
    platform. Caddy asks the platform before it requests a certificate for the name.
    """

    objects = TenantManager()

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for DNS"
        VERIFIED = "verified", "Active"
        FAILED = "failed", "Checks stopped"

    class Problem(models.TextChoices):
        NONE = "", "None"
        TXT_MISSING = "txt_missing", "The TXT record is missing"
        NOT_POINTING = "not_pointing", "The domain does not point to the platform"
        DNS_ERROR = "dns_error", "DNS did not answer"
        TAKEN = "taken", "Another store uses the domain"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="store_domains"
    )
    store = models.OneToOneField(Store, on_delete=models.CASCADE, related_name="custom_domain")
    # Lower case, ASCII (an internationalized name is kept in its xn-- form).
    hostname = models.CharField(max_length=253, db_index=True)
    # The value of the TXT record _kramio.<hostname>. Public in DNS, so not a secret.
    token = models.CharField(max_length=64)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    problem = models.CharField(max_length=20, choices=Problem.choices, blank=True)
    # Failed checks in a row of an active domain; at LOST_AFTER it goes back to pending.
    failures = models.PositiveSmallIntegerField(default=0)
    pending_since = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Several stores may wait for the same name; only one can have it.
            models.UniqueConstraint(
                fields=("hostname",),
                condition=Q(status="verified"),
                name="storedomain_unique_verified_hostname",
            ),
        ]
        indexes = [models.Index(fields=("status", "last_checked_at"))]

    def __str__(self) -> str:
        return self.hostname
