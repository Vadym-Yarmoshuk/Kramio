"""Digital delivery reacts to order events. Every handler is safe to run more than once."""

from django.conf import settings

from backend.apps.checkout.services import order_page_url
from backend.apps.digital.models import DigitalDelivery
from backend.apps.digital.services import grant_for_order, revoke_for_order
from backend.apps.emails import message as email
from backend.apps.emails.message import Button, Lines, Note, Paragraph
from backend.apps.emails.texts import day, text
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.orders.models import Order

DELIVERY_QUEUE = settings.CELERY_TASK_DEFAULT_QUEUE


def _order(event):
    return Order.objects.filter(pk=event.aggregate_id).select_related("customer", "store").first()


@subscribe("order.paid", name="digital.grant_deliveries", queue=DELIVERY_QUEUE)
def grant_deliveries(event):
    order = _order(event)
    if order is not None:
        grant_for_order(order)


@subscribe("payment.refunded", name="digital.revoke_on_full_refund", queue=DELIVERY_QUEUE)
def revoke_on_full_refund(event):
    if not event.payload.get("full"):
        return  # a partial refund keeps the downloads
    order = _order(event)
    if order is not None:
        revoke_for_order(order, "The order was fully refunded.")


@subscribe("order.status_changed", name="digital.revoke_on_cancel", queue=DELIVERY_QUEUE)
def revoke_on_cancel(event):
    to_status = event.payload.get("to_status")
    if to_status not in (Order.Status.CANCELLED, Order.Status.REFUNDED):
        return
    order = _order(event)
    if order is not None:
        revoke_for_order(order, f"The order was {to_status}.")


@subscribe(
    "digital.delivery.created", name="notifications.downloads_ready", queue=NOTIFICATIONS_QUEUE
)
def send_downloads_ready(event):
    order = _order(event)
    if order is None or order.source != Order.Source.CHECKOUT:
        return  # panel orders have no buyer order page
    deliveries = (
        DigitalDelivery.objects.filter(pk__in=event.payload.get("delivery_ids", []))
        .select_related("asset")
        .order_by("created_at")
    )
    brand = email.store_brand(order.store)
    lang = brand.language
    rows = []
    for delivery in deliveries:
        limits = []
        if delivery.download_limit is not None:
            limits.append(text(lang, "downloads.limit", count=delivery.download_limit))
        if delivery.expires_at is not None:
            limits.append(text(lang, "downloads.until", date=day(delivery.expires_at, lang)))
        rows.append((delivery.asset.name, ", ".join(limits)))
    if not rows:
        return
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "downloads.subject", number=order.number),
        blocks=[
            Paragraph(text(lang, "downloads.intro", store=brand.name)),
            Lines(rows),
            Button(text(lang, "downloads.open"), order_page_url(order)),
            Note(text(lang, "downloads.private")),
        ],
    )
