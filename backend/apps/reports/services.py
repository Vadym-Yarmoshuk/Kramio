"""Sales reports of one store (plan U3.18).

The rules match the overview: draft and cancelled orders are not sales, and an order
belongs to the day it was placed, in the store's time zone. Amounts are gross (what the
buyer pays: items minus the discount plus shipping). Net and VAT come from the order's
VAT breakdown. Refunds are the successful refunds of the orders in the period, whenever
the money went back.

The product view uses item prices before order discounts and without shipping, so its
totals differ from the other two views.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import (
    Case,
    DateField,
    DecimalField,
    F,
    IntegerField,
    Max,
    OuterRef,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Trunc

from backend.apps.checkout.tax import vat_included
from backend.apps.orders.models import Order, OrderItem
from backend.apps.orders.stats import EXCLUDED_STATUSES
from backend.apps.payments.models import Payment, Refund
from backend.apps.payments.providers import get_provider
from backend.apps.stores.models import Store

GROUPS = ("day", "week", "month")
MAX_DAYS = 366
MONEY = DecimalField(max_digits=14, decimal_places=2)
ZERO = Decimal("0.00")


@dataclass
class Totals:
    orders: int = 0
    net: Decimal = ZERO
    vat: Decimal = ZERO
    gross: Decimal = ZERO
    refunds: Decimal = ZERO

    def add(self, gross: Decimal, vat: Decimal, refunds: Decimal) -> None:
        self.orders += 1
        self.gross += gross
        self.vat += vat
        self.net += gross - vat
        self.refunds += refunds

    def as_dict(self) -> dict:
        return {
            "orders": self.orders,
            "net": self.net,
            "vat": self.vat,
            "gross": self.gross,
            "refunds": self.refunds,
            "after_refunds": self.gross - self.refunds,
        }


def orders_in(store: Store, start: date, end: date):
    """Orders placed from `start` to `end` (inclusive) in the store's time zone."""
    zone = ZoneInfo(store.timezone)
    return Order.objects.filter(
        organization_id=store.organization_id,
        store=store,
        created_at__gte=datetime.combine(start, time.min, zone),
        created_at__lt=datetime.combine(end + timedelta(days=1), time.min, zone),
    ).exclude(status__in=EXCLUDED_STATUSES)


def _order_rows(store: Store, start: date, end: date, group: str | None = None):
    items = (
        OrderItem.objects.filter(order=OuterRef("pk"))
        .values("order")
        .annotate(total=Sum(F("quantity") * F("unit_price"), output_field=MONEY))
        .values("total")
    )
    refunds = (
        Refund.objects.filter(payment__order=OuterRef("pk"), status=Refund.Status.SUCCEEDED)
        .values("payment__order")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    # The payment that collected the money; otherwise the latest attempt.
    channel = (
        Payment.objects.filter(order=OuterRef("pk"))
        .annotate(
            settled=Case(
                When(status__in=(Payment.Status.PAID, Payment.Status.REFUNDED), then=0),
                default=1,
                output_field=IntegerField(),
            )
        )
        .order_by("settled", "-created_at")
        .values("provider")[:1]
    )
    rows = orders_in(store, start, end).annotate(
        items_gross=Coalesce(Subquery(items, output_field=MONEY), ZERO, output_field=MONEY),
        refunded=Coalesce(Subquery(refunds, output_field=MONEY), ZERO, output_field=MONEY),
        channel=Coalesce(Subquery(channel), Value("")),
    )
    if group:
        rows = rows.annotate(
            period=Trunc(
                "created_at", group, output_field=DateField(), tzinfo=ZoneInfo(store.timezone)
            )
        )
    return rows.values(
        "items_gross",
        "discount_total",
        "shipping_total",
        "tax_breakdown",
        "refunded",
        "channel",
        *(("period",) if group else ()),
    )


def _amounts(row) -> tuple[Decimal, Decimal, Decimal]:
    gross = row["items_gross"] - row["discount_total"] + row["shipping_total"]
    vat = sum((Decimal(rate["vat"]) for rate in row["tax_breakdown"] or []), start=ZERO)
    return gross, vat, row["refunded"]


def period_start(day: date, group: str) -> date:
    if group == "week":
        return day - timedelta(days=day.weekday())
    if group == "month":
        return day.replace(day=1)
    return day


def _next_period(day: date, group: str) -> date:
    if group == "week":
        return day + timedelta(days=7)
    if group == "month":
        return (day.replace(day=28) + timedelta(days=4)).replace(day=1)
    return day + timedelta(days=1)


def periods_report(store: Store, start: date, end: date, group: str) -> dict:
    """Totals per day, week (from Monday) or month; periods without sales show zeros."""
    totals = Totals()
    by_period: dict[date, Totals] = {}
    day = period_start(start, group)
    while day <= end:
        by_period[day] = Totals()
        day = _next_period(day, group)
    for row in _order_rows(store, start, end, group):
        amounts = _amounts(row)
        totals.add(*amounts)
        by_period.setdefault(row["period"], Totals()).add(*amounts)
    return {
        "totals": totals.as_dict(),
        "rows": [{"period": day, **value.as_dict()} for day, value in sorted(by_period.items())],
    }


def _provider_label(code: str) -> str:
    if not code:
        return ""
    try:
        return get_provider(code).label
    except LookupError:
        return code  # a module that is no longer installed


def payments_report(store: Store, start: date, end: date) -> dict:
    """Totals per payment provider; "" means no payment in the system (e.g. panel orders)."""
    totals = Totals()
    by_channel: dict[str, Totals] = {}
    for row in _order_rows(store, start, end):
        amounts = _amounts(row)
        totals.add(*amounts)
        by_channel.setdefault(row["channel"], Totals()).add(*amounts)
    rows = [
        {"provider": code, "name": _provider_label(code), **value.as_dict()}
        for code, value in by_channel.items()
    ]
    rows.sort(key=lambda row: (-row["gross"], row["provider"]))
    return {"totals": totals.as_dict(), "rows": rows}


@dataclass
class _ProductLine:
    sku: str
    product_name: str
    quantity: int = 0
    gross: Decimal = ZERO
    vat: Decimal = ZERO


def products_report(store: Store, start: date, end: date) -> dict:
    """Quantity and item amounts per variant, before order discounts and without shipping."""
    lines: dict[str, _ProductLine] = {}
    groups = (
        OrderItem.objects.filter(order__in=orders_in(store, start, end))
        .values("variant_id", "sku", "tax_rate_percent")
        .annotate(
            name=Max("product_name"),
            units=Sum("quantity"),
            amount=Sum(F("quantity") * F("unit_price"), output_field=MONEY),
        )
    )
    for group in groups:
        line = lines.setdefault(
            str(group["variant_id"]), _ProductLine(sku=group["sku"], product_name=group["name"])
        )
        line.quantity += group["units"]
        line.gross += group["amount"]
        line.vat += vat_included(group["amount"], group["tax_rate_percent"])
    ordered = sorted(lines.items(), key=lambda item: (-item[1].gross, item[1].sku))
    return {
        "totals": {
            "quantity": sum(line.quantity for line in lines.values()),
            "net": sum((line.gross - line.vat for line in lines.values()), start=ZERO),
            "vat": sum((line.vat for line in lines.values()), start=ZERO),
            "gross": sum((line.gross for line in lines.values()), start=ZERO),
        },
        "rows": [
            {
                "variant_id": variant_id,
                "sku": line.sku,
                "product_name": line.product_name,
                "quantity": line.quantity,
                "net": line.gross - line.vat,
                "vat": line.vat,
                "gross": line.gross,
            }
            for variant_id, line in ordered
        ],
    }
