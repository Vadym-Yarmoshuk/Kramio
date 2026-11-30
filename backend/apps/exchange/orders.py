"""Orders as CSV: one row per order, the items in one cell.

The file holds the buyers' personal data (email, name, addresses). Only members who
manage orders can export it, and every export is saved in the transfer history.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

from django.utils import timezone

from backend.apps.checkout.services import ADDRESS_FIELDS

COLUMNS = [
    "number",
    "created_at",
    "store",
    "status",
    "payment_status",
    "source",
    "currency",
    "items_total",
    "discount_code",
    "discount_total",
    "shipping_total",
    "tax_total",
    "grand_total",
    "email",
    "first_name",
    "last_name",
    "phone",
    *(f"shipping_{name}" for name in ADDRESS_FIELDS),
    *(f"billing_{name}" for name in ADDRESS_FIELDS),
    "invoice_requested",
    "buyer_tax_id",
    "shipping_method",
    "shipping_carrier",
    "pickup_point",
    "items",
]


def order_rows(orders) -> Iterator[list]:
    queryset = orders.select_related("store", "customer").prefetch_related("items")
    for order in queryset.iterator(chunk_size=500):
        items = list(order.items.all())
        items_total = sum((item.unit_price * item.quantity for item in items), start=Decimal(0))
        customer = order.customer
        point = order.pickup_point or {}
        yield [
            order.number,
            timezone.localtime(order.created_at).strftime("%Y-%m-%d %H:%M"),
            order.store.name,
            order.status,
            order.payment_status,
            order.source,
            order.currency,
            items_total,
            order.discount_code,
            order.discount_total,
            order.shipping_total,
            order.tax_total,
            items_total - order.discount_total + order.shipping_total,
            customer.email,
            customer.first_name,
            customer.last_name,
            customer.phone,
            *((order.shipping_address or {}).get(name, "") for name in ADDRESS_FIELDS),
            *((order.billing_address or {}).get(name, "") for name in ADDRESS_FIELDS),
            order.invoice_requested,
            order.buyer_tax_id,
            order.shipping_method_name or order.shipping_method,
            order.shipping_carrier,
            " ".join(str(point[key]) for key in ("id", "name") if point.get(key)),
            "; ".join(f"{item.sku} x {item.quantity}" for item in items),
        ]
