from django.conf import settings
from django.core.mail import send_mail

from backend.apps.checkout.services import payment_instructions
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.orders.models import Order


def _money(amount, currency):
    return f"{amount:.2f} {currency}"


def _single_line(value):
    return " ".join(str(value).split())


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
    currency = order.currency
    lines = [
        f"- {item.product_name} ({item.sku}) x {item.quantity}: "
        f"{_money(item.unit_price * item.quantity, currency)}"
        for item in order.items.all()
    ]
    if order.shipping_method:
        lines.append(
            f"- Shipping ({order.shipping_method_name}): {_money(order.shipping_total, currency)}"
        )
    body = [
        f"Thank you for your order {order.number} at {_single_line(order.store.name)}.",
        "",
        *lines,
        "",
        f"Total: {_money(order.grand_total, currency)} (includes "
        f"{order.tax_rate_percent.normalize()}% VAT: {_money(order.tax_total, currency)})",
        "",
    ]
    payment = payment_instructions(order)
    withdrawal_days = checkout_settings(order.store).withdrawal_days
    if payment and payment["type"] == "bank_transfer":
        body += [
            "Please pay by bank transfer:",
            f"Recipient: {payment['recipient']}",
            f"Account: {payment['account']}",
            f"Title: {payment['title']}",
            f"Amount: {_money(order.grand_total, currency)}",
            f"Pay by: {payment['due_date']}",
            "",
            "We ship physical items after the payment arrives.",
        ]
    elif payment:
        body.append("Your payment is being processed. We will email you when it is confirmed.")
    body += [
        "",
        f"You can withdraw from this purchase within {withdrawal_days} days of receiving "
        "the goods, as described in the store terms.",
    ]
    send_mail(
        subject=f"Order {order.number} received",
        message="\n".join(body),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )


@subscribe("order.paid", name="notifications.payment_received", queue=NOTIFICATIONS_QUEUE)
def send_payment_received(event):
    order = _load(event)
    if order is None or order.source != Order.Source.CHECKOUT:
        return
    send_mail(
        subject=f"Payment received for order {order.number}",
        message=(
            f"We have received {_money(order.grand_total, order.currency)} "
            f"for order {order.number}.\n\nWe will let you know when it ships."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )
