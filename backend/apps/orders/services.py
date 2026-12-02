"""Order lifecycle rules shared by the merchant panel and the storefront checkout."""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import DurationField, ExpressionWrapper, F, Max, Q, Value
from django.utils import timezone

from backend.apps.catalog.inventory_models import StockItem, StockMovement
from backend.apps.events.services import record_event
from backend.apps.orders.models import Order, OrderAllocation, OrderStatusHistory

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS = {
    Order.Status.DRAFT: {Order.Status.CONFIRMED, Order.Status.CANCELLED},
    Order.Status.CONFIRMED: {Order.Status.PROCESSING, Order.Status.CANCELLED},
    Order.Status.PROCESSING: {Order.Status.SHIPPED, Order.Status.CANCELLED},
    Order.Status.SHIPPED: {Order.Status.COMPLETED},
    Order.Status.COMPLETED: {Order.Status.REFUNDED},
    Order.Status.CANCELLED: set(),
    Order.Status.REFUNDED: set(),
}
# Checkout orders must be paid before the merchant starts fulfilment.
PAYMENT_REQUIRED_FOR = {Order.Status.PROCESSING, Order.Status.SHIPPED}


class OrderRuleError(ValueError):
    """A business rule blocks the change (HTTP 409)."""


def physical_requirements(items):
    required = {}
    for item in items:
        if item.product_type == "physical":
            required[item.variant_id] = required.get(item.variant_id, 0) + item.quantity
    return required


def _available(row) -> int:
    return row.quantity - row.reserved_quantity


def reserve_stock(order, required):
    """Reserve the physical lines in sellable warehouses (plan U3.6).

    The first warehouse by priority that has every line takes the whole order. Otherwise
    each line takes what the warehouses have, in priority order, so one order may come
    from several warehouses. Stock rows are locked in a stable order.
    """
    if not required:
        return
    rows = list(
        StockItem.objects.select_for_update(of=("self",))
        .filter(
            organization_id=order.organization_id,
            warehouse__organization_id=order.organization_id,
            warehouse__sellable=True,
            variant_id__in=required,
        )
        .select_related("warehouse")
        .order_by("warehouse__priority", "warehouse__name", "warehouse_id", "variant_id")
    )
    by_key = {(row.warehouse_id, row.variant_id): row for row in rows}
    warehouses = list(dict.fromkeys(row.warehouse_id for row in rows))
    plan = []
    for warehouse_id in warehouses:
        if all(
            (warehouse_id, variant_id) in by_key
            and _available(by_key[warehouse_id, variant_id]) >= quantity
            for variant_id, quantity in required.items()
        ):
            plan = [(by_key[warehouse_id, v], quantity) for v, quantity in required.items()]
            break
    else:
        skus = {item.variant_id: item.sku for item in order.items.all()}
        for variant_id, quantity in required.items():
            remaining = quantity
            for warehouse_id in warehouses:
                row = by_key.get((warehouse_id, variant_id))
                if row is None or _available(row) <= 0:
                    continue
                taken = min(_available(row), remaining)
                plan.append((row, taken))
                remaining -= taken
                if not remaining:
                    break
            if remaining:
                raise OrderRuleError(
                    f"Not enough available stock for {skus.get(variant_id, variant_id)}: "
                    f"{quantity - remaining} of {quantity} in the sellable warehouses."
                )
    for row, quantity in plan:
        row.reserved_quantity += quantity
        row.save(update_fields=("reserved_quantity",))
    OrderAllocation.objects.bulk_create(
        OrderAllocation(
            organization_id=order.organization_id,
            order=order,
            warehouse_id=row.warehouse_id,
            variant_id=row.variant_id,
            quantity=quantity,
        )
        for row, quantity in plan
    )
    used = {row.warehouse_id: row.warehouse for row, _ in plan}
    # One warehouse: the order names it, as before. Several: see order.allocations.
    order.warehouse = next(iter(used.values())) if len(used) == 1 else None


def _allocated_rows(order):
    """The order's allocations with their stock rows, locked in a stable order."""
    allocations = list(OrderAllocation.objects.filter(order=order))
    if not allocations:
        raise OrderRuleError("This order has no stock reservation.")
    rows = {
        (row.warehouse_id, row.variant_id): row
        for row in StockItem.objects.select_for_update()
        .filter(
            organization_id=order.organization_id,
            warehouse_id__in={a.warehouse_id for a in allocations},
            variant_id__in={a.variant_id for a in allocations},
        )
        .order_by("warehouse_id", "variant_id")
    }
    return [(a, rows.get((a.warehouse_id, a.variant_id))) for a in allocations]


def _deduct_stock(order, actor):
    pairs = _allocated_rows(order)
    if any(
        row is None or row.reserved_quantity < a.quantity or row.quantity < a.quantity
        for a, row in pairs
    ):
        raise OrderRuleError("The reserved stock for this order is no longer available.")
    for allocation, stock_item in pairs:
        stock_item.quantity -= allocation.quantity
        stock_item.reserved_quantity -= allocation.quantity
        stock_item.save(update_fields=("quantity", "reserved_quantity"))
        StockMovement.objects.create(
            organization_id=order.organization_id,
            stock_item=stock_item,
            delta=-allocation.quantity,
            reason=f"Fulfilled order {order.id}",
            created_by=actor,
        )


def _release_stock(order):
    pairs = _allocated_rows(order)
    if any(row is None or row.reserved_quantity < a.quantity for a, row in pairs):
        raise OrderRuleError("The stock reservation for this order is inconsistent.")
    for allocation, stock_item in pairs:
        stock_item.reserved_quantity -= allocation.quantity
        stock_item.save(update_fields=("reserved_quantity",))
    OrderAllocation.objects.filter(order=order).delete()
    order.warehouse = None


def record_status_change(order, old_status, new_status, actor):
    OrderStatusHistory.objects.create(
        order=order, from_status=old_status, to_status=new_status, changed_by=actor
    )
    record_event(
        event_type="order.status_changed",
        aggregate_type="order",
        aggregate_id=order.id,
        organization_id=order.organization_id,
        store_id=order.store_id,
        payload={
            "from_status": old_status,
            "to_status": new_status,
            "warehouse_id": str(order.warehouse_id) if order.warehouse_id else None,
            "allocations": [
                {
                    "warehouse_id": str(allocation.warehouse_id),
                    "variant_id": str(allocation.variant_id),
                    "quantity": allocation.quantity,
                }
                for allocation in OrderAllocation.objects.filter(order=order).order_by(
                    "warehouse_id", "variant_id"
                )
            ],
        },
    )


def change_status(order, new_status, *, actor):
    """Apply one lifecycle transition. The caller must hold a row lock on `order`
    inside transaction.atomic(). Raises OrderRuleError when a rule blocks the change."""
    old_status = order.status
    if new_status not in ALLOWED_TRANSITIONS[old_status]:
        raise OrderRuleError(f"Cannot move an order from {old_status} to {new_status}.")
    if (
        new_status in PAYMENT_REQUIRED_FOR
        and order.source == Order.Source.CHECKOUT
        and order.payment_status != Order.PaymentStatus.PAID
    ):
        raise OrderRuleError("Payment for this order has not been received yet.")

    required = physical_requirements(order.items.all())
    if new_status == Order.Status.CONFIRMED:
        reserve_stock(order, required)
    elif new_status == Order.Status.SHIPPED and required:
        _deduct_stock(order, actor)
    elif (
        new_status == Order.Status.CANCELLED
        and old_status in {Order.Status.CONFIRMED, Order.Status.PROCESSING}
        and required
    ):
        _release_stock(order)

    update_fields = ["status", "warehouse", "updated_at"]
    if new_status == Order.Status.CANCELLED and order.payment_status in {
        Order.PaymentStatus.PENDING,
        Order.PaymentStatus.FAILED,
    }:
        from backend.apps.payments.models import Payment  # payments depends on orders

        Payment.objects.filter(order=order, status=Payment.Status.PENDING).update(
            status=Payment.Status.CANCELLED
        )
        order.payment_status = Order.PaymentStatus.CANCELLED
        update_fields.append("payment_status")
    order.status = new_status
    order.save(update_fields=update_fields)
    record_status_change(order, old_status, new_status, actor)


PAID = (
    Order.PaymentStatus.PAID,
    Order.PaymentStatus.PARTIALLY_REFUNDED,
    Order.PaymentStatus.REFUNDED,
)


def expire_panel_orders(now=None, batch: int = 500) -> int:
    """Cancel panel orders that stayed confirmed for the organization's
    `panel_order_expiry_days` (plan U3.6). Their reserved stock goes back."""
    now = now or timezone.now()
    open_orders = Q(source=Order.Source.PANEL, status=Order.Status.CONFIRMED) & ~Q(
        payment_status__in=PAID
    )
    candidates = (
        Order.objects.filter(open_orders, organization__panel_order_expiry_days__gt=0)
        .annotate(
            confirmed_at=Max(
                "status_history__created_at",
                filter=Q(status_history__to_status=Order.Status.CONFIRMED),
            ),
            expiry=ExpressionWrapper(
                F("organization__panel_order_expiry_days") * Value(timedelta(days=1)),
                output_field=DurationField(),
            ),
        )
        .filter(confirmed_at__lt=now - F("expiry"))
        .order_by("confirmed_at")
        .values_list("pk", flat=True)
    )
    cancelled = 0
    for order_id in list(candidates[:batch]):
        with transaction.atomic():
            order = (
                Order.objects.select_for_update(skip_locked=True)
                .filter(open_orders, pk=order_id)
                .first()
            )
            if order is None:
                continue  # changed meanwhile, or locked by someone right now
            try:
                change_status(order, Order.Status.CANCELLED, actor=None)
            except OrderRuleError:
                logger.exception("Could not expire panel order %s", order.id)
                continue
            record_event(
                event_type="order.expired",
                aggregate_type="order",
                aggregate_id=order.id,
                organization_id=order.organization_id,
                store_id=order.store_id,
                payload={"source": Order.Source.PANEL, "number": order.number},
            )
            cancelled += 1
    return cancelled
