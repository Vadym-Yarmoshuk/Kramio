from decimal import Decimal

from backend.apps.checkout.emails import order_placed, summary_of
from backend.apps.emails import message as email
from backend.apps.emails.message import Button, Paragraph
from backend.apps.emails.texts import money, text
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.orders.models import Order


def _load(event):
    return (
        Order.objects.select_related("customer", "store")
        .prefetch_related("items")
        .filter(pk=event.aggregate_id)
        .first()
    )


@subscribe("order.placed", name="notifications.order_confirmation", queue=NOTIFICATIONS_QUEUE)
def send_order_confirmation(event):
    order = _load(event)
    if order is None:
        return
    brand = email.store_brand(order.store)
    subject, blocks = order_placed(brand, summary_of(order))
    email.send(brand, to=[order.customer.email], subject=subject, blocks=blocks)


@subscribe("order.paid", name="notifications.payment_received", queue=NOTIFICATIONS_QUEUE)
def send_payment_received(event):
    order = _load(event)
    if order is None or order.source != Order.Source.CHECKOUT:
        return
    brand = email.store_brand(order.store)
    lang = brand.language
    body = text(
        lang,
        "order_paid.body",
        amount=money(order.grand_total, order.currency, lang),
        number=order.number,
    )
    blocks = [Paragraph(body)]
    if any(item.product_type == "physical" for item in order.items.all()):
        blocks.append(Paragraph(text(lang, "order_paid.will_ship")))
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "order_paid.subject", number=order.number),
        blocks=blocks,
    )


def _checkout_order(event):
    """Customer emails go only to buyers who ordered in the storefront."""
    order = _load(event)
    return order if order is not None and order.source == Order.Source.CHECKOUT else None


@subscribe("order.status_changed", name="notifications.order_shipped", queue=NOTIFICATIONS_QUEUE)
def send_order_shipped(event):
    if event.payload.get("to_status") != Order.Status.SHIPPED:
        return
    order = _checkout_order(event)
    if order is None:
        return
    brand = email.store_brand(order.store)
    lang = brand.language
    blocks = [
        Paragraph(
            text(
                lang,
                "order_shipped.body",
                number=order.number,
                store=brand.name,
                method=order.shipping_method_name or text(lang, "order_shipped.method"),
            )
        )
    ]
    for shipment in order.shipments.exclude(tracking_number=""):
        if shipment.tracking_url:
            label = text(lang, "order_shipped.track", tracking=shipment.tracking_number)
            blocks.append(Button(label, shipment.tracking_url))
        else:
            blocks.append(
                Paragraph(text(lang, "order_shipped.tracking", tracking=shipment.tracking_number))
            )
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "order_shipped.subject", number=order.number),
        blocks=blocks,
    )


@subscribe("order.expired", name="notifications.order_expired", queue=NOTIFICATIONS_QUEUE)
def send_order_expired(event):
    order = _checkout_order(event)
    if order is None:
        return
    brand = email.store_brand(order.store)
    lang = brand.language
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "order_expired.subject", number=order.number),
        blocks=[
            Paragraph(text(lang, "order_expired.body", number=order.number)),
            Button(brand.home_label, brand.home_url),
        ],
    )


@subscribe("payment.refunded", name="notifications.payment_refunded", queue=NOTIFICATIONS_QUEUE)
def send_payment_refunded(event):
    order = _checkout_order(event)
    if order is None:
        return
    brand = email.store_brand(order.store)
    lang = brand.language
    amount = money(Decimal(event.payload["amount"]), event.payload["currency"], lang)
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "refund.subject", number=order.number),
        blocks=[Paragraph(text(lang, "refund.body", amount=amount, number=order.number))],
    )
