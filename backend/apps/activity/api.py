"""The organization's activity log in the panel (plan U2.12). Guide: docs/guides/activity-log.md."""

from __future__ import annotations

from datetime import date

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from backend.apps.activity.models import ActivityEntry
from backend.apps.openapi import errors, paginated
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import ALL_METHODS, TenantMember, allows


class ActivityEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityEntry
        fields = (
            "id",
            "actor_label",
            "actor_type",
            "action",
            "object_type",
            "object_id",
            "object_repr",
            "changes",
            "request_id",
            "method",
            "path",
            "created_at",
        )


class ActivityPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


@extend_schema(
    parameters=[
        OpenApiParameter("object_type", str, description="For example catalog.product"),
        OpenApiParameter("object_id", str),
        OpenApiParameter("action", str, enum=ActivityEntry.Action.values),
        OpenApiParameter("search", str, description="Actor, object name or ID"),
        OpenApiParameter("created_from", date, description="First day (inclusive)"),
        OpenApiParameter("created_to", date, description="Last day (inclusive)"),
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="Up to 200"),
    ],
    responses={
        200: paginated("PaginatedActivityEntryList", ActivityEntrySerializer),
        **errors(400, 403),
    },
    summary="The organization's activity log (owners and admins)",
)
@api_view(["GET"])
@permission_classes([TenantMember, allows(Capability.MANAGE_MEMBERS, methods=ALL_METHODS)])
def activity(request):
    tenant = current_tenant(request)
    params = request.query_params
    entries = ActivityEntry.objects.for_tenant(tenant)
    for field in ("object_type", "object_id"):
        if params.get(field):
            entries = entries.filter(**{field: params[field]})
    if params.get("action"):
        if params["action"] not in ActivityEntry.Action.values:
            return Response({"action": "Choose created, updated or deleted."}, status=400)
        entries = entries.filter(action=params["action"])
    search = params.get("search", "").strip()
    if search:
        entries = entries.filter(
            Q(actor_label__icontains=search)
            | Q(object_repr__icontains=search)
            | Q(object_id__iexact=search)
        )
    for field, lookup in (("created_from", "gte"), ("created_to", "lte")):
        if params.get(field):
            try:
                day = date.fromisoformat(params[field])
            except ValueError:
                return Response({field: "Use a date such as 2026-01-31."}, status=400)
            entries = entries.filter(**{f"created_at__date__{lookup}": day})
    paginator = ActivityPagination()
    page = paginator.paginate_queryset(entries.order_by("-created_at", "-id"), request)
    return paginator.get_paginated_response(ActivityEntrySerializer(page, many=True).data)


@extend_schema(
    responses={200: serializers.ListSerializer(child=serializers.CharField()), **errors(403)},
    summary="Object types that appear in the activity log",
)
@api_view(["GET"])
@permission_classes([TenantMember, allows(Capability.MANAGE_MEMBERS, methods=ALL_METHODS)])
def activity_object_types(request):
    tenant = current_tenant(request)
    types = (
        ActivityEntry.objects.for_tenant(tenant)
        .order_by("object_type")
        .values_list("object_type", flat=True)
        .distinct()
    )
    return Response(list(types))
