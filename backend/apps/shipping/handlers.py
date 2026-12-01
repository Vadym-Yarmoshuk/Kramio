"""Shipping emails. Every handler is safe to run more than once."""

from backend.apps.emails import message as email
from backend.apps.emails.message import Paragraph
from backend.apps.emails.texts import text
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.orders.models import Order
from backend.apps.shipping.models import Shipment


@subscribe("shipment.status_changed", name="notifications.parcel_ready", queue=NOTIFICATIONS_QUEUE)
def send_parcel_ready(event):
    """The parcel waits at the pickup point the buyer chose."""
    if event.payload.get("to_status") != Shipment.Status.READY_FOR_PICKUP:
        return
    shipment = (
        Shipment.objects.select_related("order__customer", "order__store")
        .filter(pk=event.aggregate_id)
        .first()
    )
    if shipment is None or shipment.order.source != Order.Source.CHECKOUT:
        return
    order = shipment.order
    point = shipment.pickup_point or order.pickup_point
    where = ", ".join([point.get("name", ""), *point.get("address", [])]) if point else ""
    brand = email.store_brand(order.store)
    lang = brand.language
    values = {"store": brand.name, "number": order.number}
    body = (
        text(lang, "pickup_ready.body_at", place=where, **values)
        if where
        else text(lang, "pickup_ready.body", **values)
    )
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "pickup_ready.subject", number=order.number),
        blocks=[Paragraph(body), Paragraph(text(lang, "pickup_ready.code"))],
    )
