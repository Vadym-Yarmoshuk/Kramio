"""Invoices react to order events. Every handler is safe to run more than once."""

from django.conf import settings

from backend.apps.emails import message as email
from backend.apps.emails.message import Paragraph
from backend.apps.emails.texts import text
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
    brand = email.store_brand(invoice.store)
    lang, store = brand.language, brand.name
    body = text(
        lang, "invoice.body", number=invoice.number, order=invoice.order.number, store=store
    )
    email.send(
        brand,
        to=[invoice.order.customer.email],
        subject=text(lang, "invoice.subject", number=invoice.number, store=store),
        blocks=[Paragraph(body)],
        attachments=[(pdf.filename(invoice), pdf.render(invoice), "application/pdf")],
    )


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
    brand = email.store_brand(correction.store)
    lang, store = brand.language, brand.name
    order = correction.invoice.order
    body = text(
        lang,
        "correction.body",
        order=order.number,
        store=store,
        invoice=correction.invoice.number,
        number=correction.number,
    )
    email.send(
        brand,
        to=[order.customer.email],
        subject=text(lang, "correction.subject", number=correction.number, store=store),
        blocks=[Paragraph(body)],
        attachments=[
            (pdf.filename(correction), pdf.render_correction(correction), "application/pdf")
        ],
    )
