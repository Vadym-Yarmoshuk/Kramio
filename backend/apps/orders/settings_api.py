"""Order settings of the organization (plan U3.6)."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.openapi import errors
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions


class OrderSettingsSerializer(serializers.Serializer):
    panel_order_expiry_days = serializers.IntegerField(
        min_value=0,
        max_value=365,
        help_text=(
            "A panel order that stays confirmed (not paid, not in progress) this many days "
            "is cancelled and its stock goes back; 0: never."
        ),
    )


@extend_schema(methods=["GET"], responses={200: OrderSettingsSerializer}, summary="Order settings")
@extend_schema(
    methods=["PATCH"],
    request=OrderSettingsSerializer,
    responses={200: OrderSettingsSerializer, **errors(400, 403)},
    summary="Change how long panel orders hold stock (owners and admins)",
)
@api_view(["GET", "PATCH"])
@permission_classes(tenant_permissions(Capability.MANAGE_MEMBERS))
def order_settings(request):
    organization = current_tenant(request).organization
    if request.method == "PATCH":
        serializer = OrderSettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        value = serializer.validated_data["panel_order_expiry_days"]
        before = organization.panel_order_expiry_days
        if value != before:
            organization.panel_order_expiry_days = value
            organization.save(update_fields=["panel_order_expiry_days", "updated_at"])
            capture.record(
                request,
                organization_id=organization.id,
                action=ActivityEntry.Action.UPDATED,
                object_type="organizations.organization",
                object_id=organization.id,
                object_repr=organization.name,
                changes={"panel_order_expiry_days": [before, value]},
            )
    return Response({"panel_order_expiry_days": organization.panel_order_expiry_days})
