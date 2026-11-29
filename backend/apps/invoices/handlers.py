"""Invoices react to order events. Every handler is safe to run more than once."""

from django.conf import settings
from django.core.mail import EmailMessage

from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe
from backend.apps.invoices import pdf
from backend.apps.invoices.models import Invoice, InvoiceCorrection
from backend.apps.invoices.services import correct_refund, issue_if_requested
from backend.apps.orders.models import Order
from backend.apps.payments.models import Refund


@subscribe(
    "order.paid", name="invoices.issue_when_requested", queue=settings.CELERY_TASK_DEFAULT_QUEUE
)
def issue_when_requested(event):
    order = Order.objects.filter(pk=event.aggregate_id).first()
    if order is not None:
        issue_if_requested(order)  # returns the existing invoice on a repeat


@subscribe(
    "payment.refunded", name="invoices.correct_refund", queue=settings.CELERY_TASK_DEFAULT_QUEUE
)
def correct_refunded(event):
    refund = Refund.objects.select_related("payment").filter(pk=event.payload.get("refund_id"))
    if (found := refund.first()) is not None:
        correct_refund(found)  # returns the existing correction on a repeat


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


@subscribe(
    "invoice.corrected", name="notifications.invoice_correction_email", queue=NOTIFICATIONS_QUEUE
)
def send_correction(event):
    correction = (
        InvoiceCorrection.objects.select_related("invoice__order__customer", "store")
        .filter(pk=event.aggregate_id)
        .first()
    )
    if correction is None:
        return
    store_name = " ".join(correction.store.name.split())
    order = correction.invoice.order
    message = EmailMessage(
        subject=f"Correction invoice {correction.number} – {store_name}",
        body=(
            f"Your refund for order {order.number} at {store_name} corrects invoice "
            f"{correction.invoice.number}. The correction invoice {correction.number} is "
            "attached."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[order.customer.email],
    )
    message.attach(pdf.filename(correction), pdf.render_correction(correction), "application/pdf")
    message.send()
