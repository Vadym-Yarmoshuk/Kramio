import logging
from decimal import Decimal

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.orders.services import OrderRuleError
from backend.apps.payments.models import Refund
from backend.apps.payments.providers import InvalidWebhook, get_provider
from backend.apps.payments.services import process_provider_event, request_refund
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

logger = logging.getLogger(__name__)


class RefundSerializer(serializers.ModelSerializer):
    created_by = serializers.EmailField(source="created_by.email", read_only=True, allow_null=True)

    class Meta:
        model = Refund
        fields = (
            "id",
            "amount",
            "currency",
            "reason",
            "status",
            "provider_reference",
            "failure_reason",
            "created_by",
            "created_at",
        )
        read_only_fields = fields


class RefundCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    reason = serializers.CharField(max_length=255)


@extend_schema(
    request=OpenApiTypes.OBJECT,
    responses={
        200: inline_serializer(
            name="WebhookReceived",
            fields={
                "received": serializers.IntegerField(),
                "outcomes": serializers.ListField(child=serializers.CharField()),
            },
        ),
        **errors(400, 404),
    },
    summary="Receive a payment provider webhook",
    description=(
        "The provider's adapter verifies the signature. Each event is applied once: "
        "repeated deliveries are answered with the outcome `duplicate`."
    ),
    tags=["payments"],
)
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])  # providers retry on their own schedule; signatures guard access
def provider_webhook(request, provider_code):
    try:
        provider = get_provider(provider_code)
    except LookupError:
        return Response({"detail": "Unknown payment provider."}, status=status.HTTP_404_NOT_FOUND)
    try:
        events = provider.parse_webhook(request._request)
    except InvalidWebhook as exc:
        logger.warning(
            "Rejected payment webhook", extra={"provider": provider_code, "reason": str(exc)}
        )
        return Response({"detail": "Invalid webhook."}, status=status.HTTP_400_BAD_REQUEST)
    outcomes = [process_provider_event(provider.code, event) for event in events]
    return Response({"received": len(events), "outcomes": outcomes})


@extend_schema(
    methods=["GET"],
    responses={200: RefundSerializer(many=True), **errors(404)},
    summary="List an order's refunds",
)
@extend_schema(
    methods=["POST"],
    request=RefundCreateSerializer,
    responses={201: RefundSerializer, **errors(400, 403, 404, 409)},
    summary="Refund part or all of a paid order",
    description=(
        "The provider is asked to return the money. The refund's status shows the result "
        "(`failed` with `failure_reason` if the provider refused). Bank transfers are "
        "recorded only: return the money by hand."
    ),
)
@api_view(["GET", "POST"])
@permission_classes(tenant_permissions(Capability.RECORD_PAYMENTS))
def order_refunds(request, order_id):
    tenant = current_tenant(request)
    order = Order.objects.for_tenant(tenant).filter(pk=order_id).first()
    if order is None:
        return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        refunds = (
            Refund.objects.for_tenant(tenant)
            .filter(payment__order=order)
            .select_related("created_by")
            .order_by("created_at")
        )
        return Response(RefundSerializer(refunds, many=True).data)

    serializer = RefundCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        refund = request_refund(
            order,
            amount=serializer.validated_data["amount"],
            reason=serializer.validated_data["reason"],
            actor=request.user,
        )
    except OrderRuleError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    return Response(RefundSerializer(refund).data, status=status.HTTP_201_CREATED)
