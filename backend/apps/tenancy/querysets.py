"""Querysets that can only be narrowed to one organization through a tenant context."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Self

from django.db import models

if TYPE_CHECKING:
    from backend.apps.tenancy.context import TenantContext


class TenantQuerySet(models.QuerySet):
    """Default queryset of every organization-owned model.

    `Model.objects.for_tenant(tenant)` is the only way panel views should list or look
    up organization data; a test checks that every model with an `organization` field
    uses this queryset.
    """

    def for_tenant(self, tenant: TenantContext) -> Self:
        return self.filter(organization_id=tenant.organization_id)

    def for_organization(self, organization: Any) -> Self:
        """For code without a request, such as Celery tasks and management commands."""
        organization_id = getattr(organization, "pk", organization)
        return self.filter(organization_id=organization_id)


TenantManager = models.Manager.from_queryset(TenantQuerySet)
