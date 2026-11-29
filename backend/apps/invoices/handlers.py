"""Invoices react to order events. Every handler is safe to run more than once."""

from django.conf import settings
from django.core.mail import EmailMessage

from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.invoices import pdf
from backend.apps.invoices.models import Invoice
from backend.apps.invoices.services import issue_if_requested
from backend.apps.orders.models import Order


@subscribe(
    "order.paid", name="invoices.issue_when_requested", queue=settings.CELERY_TASK_DEFAULT_QUEUE
)
def issue_when_requested(event):
    order = Order.objects.filter(pk=event.aggregate_id).first()
    if order is not None:
        issue_if_requested(order)  # returns the existing invoice on a repeat


@subscribe("invoice.issued", name="notifications.invoice_email", queue=NOTIFICATIONS_QUEUE)
def send_invoice(event):
    invoice = (
        Invoice.objects.select_related("order__customer", "store")
        .filter(pk=event.aggregate_id)
        .first()
    )
    if invoice is None:
        return
    store_name = " ".join(invoice.store.name.split())
    message = EmailMessage(
        subject=f"Invoice {invoice.number} – {store_name}",
        body=(
            f"Your invoice {invoice.number} for order {invoice.order.number} at {store_name} "
            "is attached."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[invoice.order.customer.email],
    )
    message.attach(pdf.filename(invoice), pdf.render(invoice), "application/pdf")
    message.send()
