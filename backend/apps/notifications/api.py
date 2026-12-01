"""The member's notifications in the selected organization (plan U3.16)."""

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.activity import capture
from backend.apps.activity.models import ActivityEntry
from backend.apps.notifications.models import Notification
from backend.apps.openapi import errors
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

PAGE_SIZE = 20


class NotificationSerializer(serializers.ModelSerializer):
    read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ("id", "kind", "params", "link", "created_at", "read")

    def get_read(self, item) -> bool:
        return item.read_at is not None


class NotificationPageSerializer(serializers.Serializer):
    unread = serializers.IntegerField()
    results = NotificationSerializer(many=True)


class MarkReadSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        max_length=200,
        help_text="Notifications to mark as read; without it, all of them.",
    )


class MarkReadResultSerializer(serializers.Serializer):
    unread = serializers.IntegerField()


class NotificationSettingsSerializer(serializers.Serializer):
    low_stock_threshold = serializers.IntegerField(
        min_value=0,
        max_value=100000,
        help_text="Notify when available stock falls to this number or below; 0: never.",
    )


def _mine(request):
    return Notification.objects.for_tenant(current_tenant(request)).filter(user=request.user)


@extend_schema(
    parameters=[OpenApiParameter("unread", bool, description="Only unread notifications")],
    responses={200: NotificationPageSerializer},
    summary="My latest 20 notifications in this organization and the unread count",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def notifications(request):
    mine = _mine(request)
    shown = mine.filter(read_at__isnull=True) if request.query_params.get("unread") else mine
    return Response(
        NotificationPageSerializer(
            {
                "unread": mine.filter(read_at__isnull=True).count(),
                "results": shown.order_by("-created_at")[:PAGE_SIZE],
            }
        ).data
    )


@extend_schema(
    request=MarkReadSerializer,
    responses={200: MarkReadResultSerializer, **errors(400)},
    summary="Mark my notifications as read (some or all)",
)
@api_view(["POST"])
@permission_classes(tenant_permissions())
def mark_read(request):
    serializer = MarkReadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    unread = _mine(request).filter(read_at__isnull=True)
    chosen = unread
    if "ids" in serializer.validated_data:
        chosen = unread.filter(id__in=serializer.validated_data["ids"])
    chosen.update(read_at=timezone.now())
    return Response({"unread": unread.count()})


@extend_schema(
    methods=["GET"],
    responses={200: NotificationSettingsSerializer},
    summary="The organization's notification settings",
)
@extend_schema(
    methods=["PATCH"],
    request=NotificationSettingsSerializer,
    responses={200: NotificationSettingsSerializer, **errors(400, 403)},
    summary="Change the low stock threshold (owners and admins)",
)
@api_view(["GET", "PATCH"])
@permission_classes(tenant_permissions(Capability.MANAGE_MEMBERS))
def notification_settings(request):
    organization = current_tenant(request).organization
    if request.method == "PATCH":
        serializer = NotificationSettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        value = serializer.validated_data["low_stock_threshold"]
        if value != organization.low_stock_threshold:
            before = organization.low_stock_threshold
            organization.low_stock_threshold = value
            organization.save(update_fields=["low_stock_threshold", "updated_at"])
            capture.record(
                request,
                organization_id=organization.id,
                action=ActivityEntry.Action.UPDATED,
                object_type="organizations.organization",
                object_id=organization.id,
                object_repr=organization.name,
                changes={"low_stock_threshold": [before, value]},
            )
    return Response({"low_stock_threshold": organization.low_stock_threshold})
