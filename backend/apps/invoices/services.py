"""Issuing invoices for paid orders.

An invoice is a snapshot: the seller, the buyer, the lines and the VAT per rate are copied
when it is issued. Numbers run per store and year (`FV/1/2026`), have no gaps and are
given out under a row lock in the same transaction as the invoice.

Not tax advice: check the invoice content and numbering with an accountant for your
country. Corrections (credit notes) for refunds are not implemented yet.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from backend.apps.checkout.tax import split_discount
from backend.apps.events.services import record_event
from backend.apps.invoices.models import Invoice, InvoiceCounter, InvoiceSettings
from backend.apps.orders.models import Order

logger = logging.getLogger(__name__)
CENT = Decimal("0.01")
INVOICEABLE = (Order.PaymentStatus.PAID, Order.PaymentStatus.PARTIALLY_REFUNDED)


class InvoiceError(Exception):
    """The invoice cannot be issued; the message is for the merchant."""


def invoice_settings(store) -> InvoiceSettings:
    settings_row, _ = InvoiceSettings.objects.get_or_create(store=store)
    return settings_row


def _seller(store, settings_row) -> dict:
    from backend.apps.checkout.store_settings import checkout_settings

    checkout = checkout_settings(store)
    return {
        "name": settings_row.seller_name.strip(),
        "address": [
            line.strip() for line in settings_row.seller_address.splitlines() if line.strip()
        ],
        "tax_id": settings_row.seller_tax_id.strip(),
        "bank_account": checkout.bank_account.strip() if checkout.bank_transfer_enabled else "",
    }


def _buyer(order: Order) -> dict:
    address = order.billing_address or order.shipping_address or {}
    person = " ".join(
        part for part in (address.get("first_name"), address.get("last_name")) if part
    ) or " ".join(part for part in (order.customer.first_name, order.customer.last_name) if part)
    lines = [
        address.get("line1", ""),
        address.get("line2", ""),
        " ".join(part for part in (address.get("postal_code"), address.get("city")) if part),
        address.get("country_code", ""),
    ]
    return {
        "name": address.get("company") or person or order.customer.email,
        "person": person if address.get("company") else "",
        "address": [line for line in lines if line],
        "tax_id": order.buyer_tax_id,
        "email": order.customer.email,
    }


def _lines(order: Order) -> list[dict]:
    """Order items, the discount per VAT rate and shipping, as gross amounts."""
    items = list(order.items.all())
    lines = [
        {
            "name": item.product_name,
            "sku": item.sku,
            "quantity": item.quantity,
            "unit_gross": str(item.unit_price),
            "rate": str(item.tax_rate_percent.quantize(CENT)),
            "gross": str((item.unit_price * item.quantity).quantize(CENT)),
        }
        for item in items
    ]
    if order.discount_total:
        groups: dict[Decimal, Decimal] = {}
        for item in items:
            groups[item.tax_rate_percent] = (
                groups.get(item.tax_rate_percent, Decimal("0")) + item.unit_price * item.quantity
            )
        for rate, share in sorted(
            split_discount(groups, order.discount_total).items(), reverse=True
        ):
            if share:
                lines.append(
                    {
                        "name": f"discount:{order.discount_code}",
                        "sku": "",
                        "quantity": 1,
                        "unit_gross": str(-share),
                        "rate": str(rate.quantize(CENT)),
                        "gross": str(-share),
                    }
                )
    if order.shipping_total:
        lines.append(
            {
                "name": f"shipping:{order.shipping_method_name or order.shipping_method}",
                "sku": "",
                "quantity": 1,
                "unit_gross": str(order.shipping_total),
                "rate": str(order.tax_rate_percent.quantize(CENT)),
                "gross": str(order.shipping_total),
            }
        )
    return lines


def _payment(order: Order) -> tuple[dict, date]:
    """Payment details and the date of sale (the local date of the payment)."""
    payment = order.payments.filter(paid_at__isnull=False).order_by("-paid_at").first()
    paid_at = payment.paid_at if payment and payment.paid_at else timezone.now()
    paid_on = timezone.localdate(paid_at)
    return {"method": payment.provider if payment else "", "paid_on": paid_on.isoformat()}, paid_on


def issue_invoice(order: Order, *, actor=None) -> tuple[Invoice, bool]:
    """Issue the invoice of a paid order. Returns (invoice, created); an order has at most
    one invoice, so repeating the call returns the first one."""
    with transaction.atomic():
        locked = (
            Order.objects.select_for_update()
            .select_related("store", "customer")
            .filter(pk=order.pk)
            .get()
        )
        existing = Invoice.objects.filter(order=locked).first()
        if existing is not None:
            return existing, False
        if locked.payment_status not in INVOICEABLE:
            raise InvoiceError("Only paid orders get an invoice.")
        store = locked.store
        settings_row = invoice_settings(store)
        if not settings_row.complete:
            raise InvoiceError(
                "Fill in the seller's name, address and tax ID in the store's invoice settings."
            )
        # One issuer at a time per store: the settings row is the lock for the counter.
        settings_row = InvoiceSettings.objects.select_for_update().get(pk=settings_row.pk)
        issue_date = timezone.localdate()
        counter, _ = InvoiceCounter.objects.get_or_create(store=store, year=issue_date.year)
        counter.last_number += 1
        counter.save(update_fields=("last_number",))
        payment, sale_date = _payment(locked)
        breakdown = locked.tax_breakdown
        total_vat = sum((Decimal(row["vat"]) for row in breakdown), start=Decimal("0"))
        total_gross = locked.grand_total.quantize(CENT)
        invoice = Invoice.objects.create(
            organization_id=locked.organization_id,
            store=store,
            order=locked,
            number=f"{settings_row.number_prefix}/{counter.last_number}/{issue_date.year}",
            year=issue_date.year,
            sequence=counter.last_number,
            issue_date=issue_date,
            sale_date=sale_date,
            place_of_issue=settings_row.place_of_issue,
            locale=store.default_locale,
            currency=locked.currency,
            seller=_seller(store, settings_row),
            buyer=_buyer(locked),
            lines=_lines(locked),
            tax_breakdown=breakdown,
            total_net=total_gross - total_vat,
            total_vat=total_vat,
            total_gross=total_gross,
            payment=payment,
            footer=settings_row.footer,
            issued_by=actor,
        )
        record_event(
            event_type="invoice.issued",
            aggregate_type="invoice",
            aggregate_id=invoice.id,
            organization_id=invoice.organization_id,
            store_id=store.id,
            payload={"order_id": str(locked.id), "number": invoice.number},
        )
    return invoice, True


def issue_if_requested(order: Order) -> Invoice | None:
    """For the order.paid handler: issue when the buyer asked for an invoice at checkout.
    Incomplete seller settings are logged, not raised: the merchant issues it later."""
    if not order.invoice_requested:
        return None
    try:
        invoice, _ = issue_invoice(order)
    except InvoiceError as exc:
        logger.warning("Invoice for order %s not issued: %s", order.id, exc)
        return None
    return invoice
