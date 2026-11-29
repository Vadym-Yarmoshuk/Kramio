"""Shipping emails. Every handler is safe to run more than once."""

from django.conf import settings
from django.core.mail import send_mail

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
    store_name = " ".join(order.store.name.split())
    send_mail(
        subject=f"Order {order.number} is ready for pickup",
        message=(
            f"Your parcel from {store_name} (order {order.number}) is waiting for you"
            + (f" at {where}" if where else "")
            + ". The carrier sends the pickup code to your phone or email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )
