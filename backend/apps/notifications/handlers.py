"""Panel notifications from outbox events (plan U3.16). Safe to run more than once."""

from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.notifications.models import Notification
from backend.apps.notifications.services import notify
from backend.apps.orders.models import Order
from backend.apps.tenancy.capabilities import Capability

ORDERS = (Capability.MANAGE_ORDERS,)
PAYMENTS = (Capability.MANAGE_ORDERS, Capability.RECORD_PAYMENTS)


def _order(event):
    return Order.objects.filter(pk=event.aggregate_id).prefetch_related("items").first()


def _order_notice(event, kind, capabilities, **extra):
    order = _order(event)
    if order is None:
        return
    notify(
        order.organization_id,
        kind,
        capabilities=capabilities,
        params={"number": order.number, **extra},
        link=f"/orders/{order.id}",
        event_id=event.id,
    )


@subscribe("order.placed", name="panel.notify_order_placed", queue=NOTIFICATIONS_QUEUE)
def order_placed(event):
    order = _order(event)
    if order is None:
        return
    notify(
        order.organization_id,
        Notification.Kind.ORDER_PLACED,
        capabilities=ORDERS,
        params={
            "number": order.number,
            "total": str(order.grand_total),
            "currency": order.currency,
        },
        link=f"/orders/{order.id}",
        event_id=event.id,
    )


@subscribe("order.expired", name="panel.notify_order_expired", queue=NOTIFICATIONS_QUEUE)
def order_expired(event):
    """Plan U3.6: a panel order was cancelled after its reservation expired. Unpaid
    storefront orders also expire, but nobody needs a notice for an abandoned payment."""
    if event.payload.get("source") != Order.Source.PANEL:
        return
    _order_notice(event, Notification.Kind.ORDER_EXPIRED, ORDERS)


@subscribe("payment.failed", name="panel.notify_payment_failed", queue=NOTIFICATIONS_QUEUE)
def payment_failed(event):
    _order_notice(event, Notification.Kind.PAYMENT_FAILED, PAYMENTS)


@subscribe("payment.needs_review", name="panel.notify_payment_review", queue=NOTIFICATIONS_QUEUE)
def payment_needs_review(event):
    _order_notice(event, Notification.Kind.PAYMENT_NEEDS_REVIEW, PAYMENTS)


@subscribe("payment.refunded", name="panel.notify_refund", queue=NOTIFICATIONS_QUEUE)
def payment_refunded(event):
    _order_notice(
        event,
        Notification.Kind.PAYMENT_REFUNDED,
        PAYMENTS,
        amount=str(event.payload.get("amount", "")),
        currency=event.payload.get("currency", ""),
    )


@subscribe("stock.low", name="panel.notify_low_stock", queue=NOTIFICATIONS_QUEUE)
def stock_low(event):
    from backend.apps.catalog.inventory_models import StockItem

    item = (
        StockItem.objects.select_related("variant__product", "warehouse")
        .filter(pk=event.aggregate_id)
        .first()
    )
    if item is None:
        return
    notify(
        item.organization_id,
        Notification.Kind.STOCK_LOW,
        capabilities=(Capability.ADJUST_STOCK,),
        params={
            "sku": item.variant.sku,
            "product": item.variant.product.name,
            "warehouse": item.warehouse.name,
            "available": event.payload.get("available"),
        },
        link="/inventory",
        event_id=event.id,
    )


@subscribe("review.submitted", name="panel.notify_review", queue=NOTIFICATIONS_QUEUE)
def review_submitted(event):
    """Plan U3.11: a buyer wrote or sent again a review; catalog roles approve it."""
    from backend.apps.reviews.models import Review

    review = Review.objects.filter(pk=event.aggregate_id).select_related("product").first()
    if review is None:
        return
    notify(
        review.organization_id,
        Notification.Kind.REVIEW_SUBMITTED,
        capabilities=(Capability.MANAGE_CATALOG,),
        params={"product": review.product.name, "rating": review.rating},
        link="/reviews",
        event_id=event.id,
    )


def _domain_notice(event, kind):
    """Plan U3.12: changes of a store's own domain go to the roles that manage stores."""
    from backend.apps.stores.models import Store

    store = Store.objects.filter(pk=event.store_id).first()
    if store is None:
        return
    notify(
        store.organization_id,
        kind,
        capabilities=(Capability.MANAGE_STORES,),
        params={"hostname": event.payload.get("hostname", ""), "store": store.name},
        link=f"/stores/{store.id}?tab=domain",
        event_id=event.id,
    )


@subscribe("domain.verified", name="panel.notify_domain_verified", queue=NOTIFICATIONS_QUEUE)
def domain_verified(event):
    _domain_notice(event, Notification.Kind.DOMAIN_VERIFIED)


@subscribe("domain.failed", name="panel.notify_domain_failed", queue=NOTIFICATIONS_QUEUE)
def domain_failed(event):
    _domain_notice(event, Notification.Kind.DOMAIN_FAILED)


@subscribe("domain.lost", name="panel.notify_domain_lost", queue=NOTIFICATIONS_QUEUE)
def domain_lost(event):
    _domain_notice(event, Notification.Kind.DOMAIN_LOST)
