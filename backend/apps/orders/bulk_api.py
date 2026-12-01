"""Bulk status change on the order list (plan U3.14)."""

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.orders.services import OrderRuleError, change_status
from backend.apps.tenancy.bulk import BulkIdsField, BulkResult, BulkResultSerializer
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions


class BulkOrderStatusSerializer(serializers.Serializer):
    order_ids = BulkIdsField()
    status = serializers.ChoiceField(choices=Order.Status.choices)


@extend_schema(
    request=BulkOrderStatusSerializer,
    responses={200: BulkResultSerializer, **errors(400, 403)},
    summary="Change the status of up to 200 orders",
    description=(
        "Each order in its own transaction, with the same rules as one order (allowed "
        "transitions, payment, stock). The answer lists the orders left unchanged."
    ),
)
@api_view(["POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_ORDERS))
def bulk_order_status(request):
    serializer = BulkOrderStatusSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    ids, target = serializer.validated_data["order_ids"], serializer.validated_data["status"]
    tenant = current_tenant(request)
    result = BulkResult()
    for order_id in ids:
        with transaction.atomic():
            order = Order.objects.for_tenant(tenant).select_for_update().filter(pk=order_id).first()
            if order is None:
                result.not_found += 1
                continue
            if order.status == target:
                result.skip(order.id, order.number, f"The order is already {target}.")
                continue
            try:
                change_status(order, target, actor=request.user)
            except OrderRuleError as exc:
                transaction.set_rollback(True)
                result.skip(order.id, order.number, str(exc))
                continue
            result.changed += 1
    return Response(result.data())
