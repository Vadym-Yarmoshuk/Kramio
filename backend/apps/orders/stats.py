"""Sales statistics for the merchant dashboard."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from django.db.models import Count, DecimalField, F, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.api import membership_required
from backend.apps.orders.models import Order, OrderItem
from backend.apps.stores.models import Store

# Draft orders are not sales yet; cancelled orders never became sales.
EXCLUDED_STATUSES = (Order.Status.DRAFT, Order.Status.CANCELLED)
MONEY = DecimalField(max_digits=14, decimal_places=2)
ZERO = Decimal("0.00")


def _totals(orders):
    items = OrderItem.objects.filter(order__in=orders).aggregate(
        revenue=Coalesce(Sum(F("quantity") * F("unit_price"), output_field=MONEY), ZERO)
    )
    shipping = orders.aggregate(
        shipping=Coalesce(Sum("shipping_total", output_field=MONEY), ZERO), count=Count("id")
    )
    revenue = items["revenue"] + shipping["shipping"]
    count = shipping["count"]
    return {
        "orders": count,
        "revenue": str(revenue),
        "average_order_value": str((revenue / count).quantize(Decimal("0.01")) if count else ZERO),
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_stats(request):
    membership, error = membership_required(request)
    if error:
        return error
    try:
        store_id = UUID(request.query_params.get("store_id", ""))
        days = min(max(int(request.query_params.get("days", "30")), 7), 365)
    except ValueError:
        return Response({"detail": "Provide a valid store_id and days."}, status=400)
    store = Store.objects.filter(id=store_id, organization=membership.organization).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=404)

    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    base = Order.objects.filter(organization=membership.organization, store=store).exclude(
        status__in=EXCLUDED_STATUSES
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
        .annotate(count=Count("id"), shipping=Sum("shipping_total", output_field=MONEY))
    }
    series = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        orders_row = order_days.get(day, {})
        revenue = item_days.get(day, ZERO) + (orders_row.get("shipping") or ZERO)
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
