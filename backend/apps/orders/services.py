"""Order lifecycle rules shared by the merchant panel and the storefront checkout."""

from backend.apps.catalog.inventory_models import StockItem, StockMovement
from backend.apps.events.services import record_event
from backend.apps.orders.models import Order, OrderStatusHistory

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


def _locked_rows(order, required, warehouse_id=None):
    queryset = StockItem.objects.select_for_update().filter(
        organization_id=order.organization_id,
        warehouse__organization_id=order.organization_id,
        variant_id__in=required,
    )
    if warehouse_id is not None:
        queryset = queryset.filter(warehouse_id=warehouse_id)
    return queryset


def reserve_stock(order, required):
    """Reserve every physical line in one warehouse. Locks stock rows in a stable order."""
    if not required:
        return
    stock_rows = list(
        _locked_rows(order, required)
        .select_related("warehouse")
        .order_by("warehouse__name", "variant__sku")
    )
    for warehouse_id in dict.fromkeys(row.warehouse_id for row in stock_rows):
        rows = {row.variant_id: row for row in stock_rows if row.warehouse_id == warehouse_id}
        if all(
            variant_id in rows
            and rows[variant_id].quantity - rows[variant_id].reserved_quantity >= quantity
            for variant_id, quantity in required.items()
        ):
            order.warehouse = rows[next(iter(required))].warehouse
            for variant_id, quantity in required.items():
                rows[variant_id].reserved_quantity += quantity
                rows[variant_id].save(update_fields=("reserved_quantity",))
            return
    raise OrderRuleError("No single warehouse has enough available stock for every order item.")


def _deduct_stock(order, required, actor):
    if order.warehouse_id is None:
        raise OrderRuleError("This order has no stock reservation.")
    rows = {row.variant_id: row for row in _locked_rows(order, required, order.warehouse_id)}
    if any(
        variant_id not in rows
        or rows[variant_id].reserved_quantity < quantity
        or rows[variant_id].quantity < quantity
        for variant_id, quantity in required.items()
    ):
        raise OrderRuleError("The reserved stock for this order is no longer available.")
    for variant_id, quantity in required.items():
        stock_item = rows[variant_id]
        stock_item.quantity -= quantity
        stock_item.reserved_quantity -= quantity
        stock_item.save(update_fields=("quantity", "reserved_quantity"))
        StockMovement.objects.create(
            organization_id=order.organization_id,
            stock_item=stock_item,
            delta=-quantity,
            reason=f"Fulfilled order {order.id}",
            created_by=actor,
        )


def _release_stock(order, required):
    if order.warehouse_id is None:
        raise OrderRuleError("This order has no stock reservation to release.")
    rows = {row.variant_id: row for row in _locked_rows(order, required, order.warehouse_id)}
    if any(
        variant_id not in rows or rows[variant_id].reserved_quantity < quantity
        for variant_id, quantity in required.items()
    ):
        raise OrderRuleError("The stock reservation for this order is inconsistent.")
    for variant_id, quantity in required.items():
        rows[variant_id].reserved_quantity -= quantity
        rows[variant_id].save(update_fields=("reserved_quantity",))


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
        _deduct_stock(order, required, actor)
    elif (
        new_status == Order.Status.CANCELLED
        and old_status in {Order.Status.CONFIRMED, Order.Status.PROCESSING}
        and required
    ):
        _release_stock(order, required)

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
