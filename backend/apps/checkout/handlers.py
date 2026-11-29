from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail

from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.orders.models import Order
from backend.apps.payments.services import payment_instructions


def _money(amount, currency):
    return f"{amount:.2f} {currency}"


def _vat_summary(order):
    """'includes 23% VAT: 21.88 PLN' or, with several rates, each rate's VAT."""
    rows = order.tax_breakdown
    total = _money(order.tax_total, order.currency)
    if len(rows) > 1:
        parts = ", ".join(
            f"{Decimal(row['rate']).normalize()}%: {_money(Decimal(row['vat']), order.currency)}"
            for row in rows
        )
        return f"includes VAT: {total} ({parts})"
    rate = Decimal(rows[0]["rate"]) if rows else order.tax_rate_percent
    return f"includes {rate.normalize()}% VAT: {total}"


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
    if order.discount_total:
        lines.append(
            f"- Discount ({_single_line(order.discount_code)}): "
            f"-{_money(order.discount_total, currency)}"
        )
    if order.shipping_method:
        lines.append(
            f"- Shipping ({order.shipping_method_name}): {_money(order.shipping_total, currency)}"
        )
    body = [
        f"Thank you for your order {order.number} at {_single_line(order.store.name)}.",
        "",
        *lines,
        "",
        f"Total: {_money(order.grand_total, currency)} ({_vat_summary(order)})",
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
    physical = any(item.product_type == "physical" for item in order.items.all())
    if physical:
        body += [
            "",
            f"You can withdraw from the purchase of physical goods within {withdrawal_days} "
            "days of receiving them, as described in the store terms.",
        ]
    if order.digital_delivery_consent_at:
        body += [
            "",
            "Digital products: at checkout you asked us to deliver them at once and "
            "acknowledged that you lose the right of withdrawal for them when the delivery "
            f"starts (confirmed {order.digital_delivery_consent_at:%Y-%m-%d %H:%M} UTC).",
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
    message = (
        f"We have received {_money(order.grand_total, order.currency)} for order {order.number}."
    )
    if any(item.product_type == "physical" for item in order.items.all()):
        message += "\n\nWe will let you know when it ships."
    send_mail(
        subject=f"Payment received for order {order.number}",
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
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
    tracking = [
        f"{shipment.tracking_number} {shipment.tracking_url}".strip()
        for shipment in order.shipments.exclude(tracking_number="")
    ]
    tracking_text = ("\n\nTracking: " + ", ".join(tracking)) if tracking else ""
    send_mail(
        subject=f"Order {order.number} has shipped",
        message=(
            f"Good news: your order {order.number} from {_single_line(order.store.name)} "
            f"is on its way ({order.shipping_method_name or 'shipping'}).{tracking_text}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )


@subscribe("order.expired", name="notifications.order_expired", queue=NOTIFICATIONS_QUEUE)
def send_order_expired(event):
    order = _checkout_order(event)
    if order is None:
        return
    send_mail(
        subject=f"Order {order.number} was cancelled",
        message=(
            f"We did not receive the payment for order {order.number} in time, so it was "
            "cancelled and the items were released. You are welcome to order again."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )


@subscribe("payment.refunded", name="notifications.payment_refunded", queue=NOTIFICATIONS_QUEUE)
def send_payment_refunded(event):
    order = _checkout_order(event)
    if order is None:
        return
    amount = _money(Decimal(event.payload["amount"]), event.payload["currency"])
    send_mail(
        subject=f"Refund for order {order.number}",
        message=f"We have refunded {amount} for order {order.number}.",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.customer.email],
    )
