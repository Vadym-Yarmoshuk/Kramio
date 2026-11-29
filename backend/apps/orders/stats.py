"""Sales statistics for the merchant dashboard."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from django.db.models import Count, DecimalField, F, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.openapi import errors
from backend.apps.orders.models import Order, OrderItem
from backend.apps.stores.models import Store
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import TenantMember

# Draft orders are not sales yet; cancelled orders never became sales.
# Revenue = items - discounts + shipping (what buyers pay). Top products use item prices
# before order discounts.
EXCLUDED_STATUSES = (Order.Status.DRAFT, Order.Status.CANCELLED)
MONEY = DecimalField(max_digits=14, decimal_places=2)
ZERO = Decimal("0.00")
# Amounts on the order itself, added to the sum of the order lines.
ORDER_LEVEL_AMOUNT = F("shipping_total") - F("discount_total")


def _totals(orders):
    items = OrderItem.objects.filter(order__in=orders).aggregate(
        revenue=Coalesce(Sum(F("quantity") * F("unit_price"), output_field=MONEY), ZERO)
    )
    order_level = orders.aggregate(
        amount=Coalesce(Sum(ORDER_LEVEL_AMOUNT, output_field=MONEY), ZERO), count=Count("id")
    )
    revenue = items["revenue"] + order_level["amount"]
    count = order_level["count"]
    return {
        "orders": count,
        "revenue": str(revenue),
        "average_order_value": str((revenue / count).quantize(Decimal("0.01")) if count else ZERO),
    }


class PeriodTotalsSerializer(serializers.Serializer):
    orders = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)
    average_order_value = serializers.DecimalField(max_digits=14, decimal_places=2)


class DailySalesSerializer(serializers.Serializer):
    date = serializers.DateField()
    orders = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)


class TopProductSerializer(serializers.Serializer):
    product_name = serializers.CharField()
    quantity = serializers.IntegerField()
    revenue = serializers.DecimalField(max_digits=14, decimal_places=2)


class OrderStatsSerializer(serializers.Serializer):
    store_id = serializers.UUIDField()
    currency = serializers.CharField()
    days = serializers.IntegerField()
    current = PeriodTotalsSerializer()
    previous = PeriodTotalsSerializer()
    awaiting_payment = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    series = DailySalesSerializer(many=True)
    top_products = TopProductSerializer(many=True)


@extend_schema(
    parameters=[
        OpenApiParameter("store_id", str, required=True),
        OpenApiParameter("days", int, description="7–365, default 30"),
    ],
    responses={200: OrderStatsSerializer, **errors(400, 404)},
    summary="Dashboard sales statistics",
)
@api_view(["GET"])
@permission_classes([TenantMember])
def order_stats(request):
    tenant = current_tenant(request)
    try:
        store_id = UUID(request.query_params.get("store_id", ""))
        days = min(max(int(request.query_params.get("days", "30")), 7), 365)
    except ValueError:
        return Response({"detail": "Provide a valid store_id and days."}, status=400)
    store = Store.objects.for_tenant(tenant).filter(id=store_id).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=404)

    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    base = (
        Order.objects.for_tenant(tenant).filter(store=store).exclude(status__in=EXCLUDED_STATUSES)
    )
    current = base.filter(created_at__date__gte=start)
    previous = base.filter(created_at__date__gte=previous_start, created_at__date__lt=start)

    item_days = {
        row["day"]: row["revenue"]
        for row in OrderItem.objects.filter(order__in=current)
        .annotate(day=TruncDate("order__created_at"))
        .values("day")
        .annotate(revenue=Sum(F("quantity") * F("unit_price"), output_field=MONEY))
    }
    order_days = {
        row["day"]: row
        for row in current.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"), order_level=Sum(ORDER_LEVEL_AMOUNT, output_field=MONEY))
    }
    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        orders_row = order_days.get(day, {})
        revenue = item_days.get(day, ZERO) + (orders_row.get("order_level") or ZERO)
        series.append(
            {"date": day.isoformat(), "orders": orders_row.get("count", 0), "revenue": str(revenue)}
        )

    top_products = [
        {
            "product_name": row["product_name"],
            "quantity": row["units"],
            "revenue": str(row["revenue"]),
        }
        for row in OrderItem.objects.filter(order__in=current)
        .values("product_name")
        .annotate(
            # Not named "quantity": that would shadow the field used in `revenue`.
            units=Sum("quantity"),
            revenue=Sum(F("quantity") * F("unit_price"), output_field=MONEY),
        )
        .order_by("-revenue", "product_name")[:5]
    ]
    return Response(
        {
            "store_id": str(store.id),
            "currency": store.default_currency,
            "days": days,
            "current": _totals(current),
            "previous": _totals(previous),
            "awaiting_payment": current.filter(payment_status=Order.PaymentStatus.PENDING).count(),
            "by_status": {
                row["status"]: row["count"]
                for row in current.values("status").annotate(count=Count("id"))
            },
            "series": series,
            "top_products": top_products,
        }
    )
