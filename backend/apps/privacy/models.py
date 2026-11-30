from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.tenancy.querysets import TenantManager


class PrivacySettings(models.Model):
    """An organization's data retention choices (GDPR, plan U2.13)."""

    objects = TenantManager()

    organization = models.OneToOneField(
        Organization, on_delete=models.CASCADE, primary_key=True, related_name="privacy"
    )
    # Erase customers with no order (and no new customer record) for this many months;
    # empty: never automatically.
    anonymize_customers_after_months = models.PositiveSmallIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "privacy settings"

    def __str__(self) -> str:
        return f"Privacy settings of {self.organization_id}"
