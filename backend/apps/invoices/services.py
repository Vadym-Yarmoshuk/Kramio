"""Issuing invoices for paid orders.

An invoice is a snapshot: the seller, the buyer, the lines and the VAT per rate are copied
when it is issued. Numbers run per store and year (`FV/1/2026`), have no gaps and are
given out under a row lock in the same transaction as the invoice.

A refund of an invoiced order gets a correction invoice (`KOR/1/2026`, its own series).
Refunds are amounts, not lines, so the refund is split over the VAT rates in proportion
to what is left of each rate (the same rule as for a discount).

Not tax advice: check the invoice content, the numbering and the way a refund is split
over VAT rates with an accountant for your country.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from backend.apps.checkout.tax import split_discount, vat_included
from backend.apps.events.services import record_event
from backend.apps.invoices.models import (
    Invoice,
    InvoiceCorrection,
    InvoiceCounter,
    InvoiceSettings,
)
from backend.apps.orders.models import Order
from backend.apps.payments.models import Refund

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


def _next_number(store, kind: str, year: int) -> int:
    """Next number of a series. The caller holds the store's settings row lock."""
    counter, _ = InvoiceCounter.objects.get_or_create(store=store, kind=kind, year=year)
    counter.last_number += 1
    counter.save(update_fields=("last_number",))
    return counter.last_number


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
        # One issuer at a time per store: the settings row is the lock for the counters.
        settings_row = InvoiceSettings.objects.select_for_update().get(pk=settings_row.pk)
        issue_date = timezone.localdate()
        sequence = _next_number(store, InvoiceCounter.Kind.INVOICE, issue_date.year)
        payment, sale_date = _payment(locked)
        breakdown = locked.tax_breakdown
        total_vat = sum((Decimal(row["vat"]) for row in breakdown), start=Decimal("0"))
        total_gross = locked.grand_total.quantize(CENT)
        invoice = Invoice.objects.create(
            organization_id=locked.organization_id,
            store=store,
            order=locked,
            number=f"{settings_row.number_prefix}/{sequence}/{issue_date.year}",
            year=issue_date.year,
            sequence=sequence,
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
        # Refunds made before the invoice get their corrections now, after the invoice.
        for refund in Refund.objects.filter(
            payment__order=locked, status=Refund.Status.SUCCEEDED
        ).order_by("created_at"):
            _issue_correction(invoice, refund, settings_row, actor=actor)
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


# --- Corrections -----------------------------------------------------------------------


def remaining_by_rate(invoice: Invoice) -> dict[Decimal, tuple[Decimal, Decimal]]:
    """Gross and VAT per rate still on the invoice after its corrections."""
    remaining: dict[Decimal, tuple[Decimal, Decimal]] = {
        Decimal(row["rate"]): (Decimal(row["gross"]), Decimal(row["vat"]))
        for row in invoice.tax_breakdown
    }
    for correction in invoice.corrections.all():
        for row in correction.rows:
            rate = Decimal(row["rate"])
            gross, vat = remaining.get(rate, (Decimal("0"), Decimal("0")))
            remaining[rate] = (gross + Decimal(row["gross"]), vat + Decimal(row["vat"]))
    return remaining


def _issue_correction(
    invoice: Invoice, refund: Refund, settings_row: InvoiceSettings, *, actor=None
) -> InvoiceCorrection | None:
    """Correction for one succeeded refund. The caller holds the order lock and the store's
    settings row lock. Returns None when there is nothing left to correct."""
    existing = InvoiceCorrection.objects.filter(refund=refund).first()
    if existing is not None:
        return existing
    if refund.currency != invoice.currency:
        logger.warning("Refund %s not corrected: its currency differs.", refund.id)
        return None
    remaining = remaining_by_rate(invoice)
    left = sum((gross for gross, _ in remaining.values()), start=Decimal("0"))
    if left <= 0:
        logger.warning("Refund %s not corrected: the invoice is corrected to 0.", refund.id)
        return None
    if refund.amount >= left:
        # The rest of the invoice: every rate goes to zero exactly.
        shares = {rate: gross for rate, (gross, _) in remaining.items()}
    else:
        shares = split_discount(
            {rate: gross for rate, (gross, _) in remaining.items() if gross > 0}, refund.amount
        )
    rows = []
    for rate in sorted(shares, reverse=True):
        share = shares[rate]
        if not share:
            continue
        before_gross, before_vat = remaining[rate]
        after_gross = before_gross - share
        # VAT of the change = VAT after minus VAT before, so the invoice and its
        # corrections always add up to the VAT of what is left.
        vat = vat_included(after_gross, rate) - before_vat
        rows.append(
            {
                "rate": str(rate.quantize(CENT)),
                "before_gross": str(before_gross),
                "gross": str(-share),
                "net": str(-share - vat),
                "vat": str(vat),
                "after_gross": str(after_gross),
            }
        )
    total_gross = sum((Decimal(row["gross"]) for row in rows), start=Decimal("0"))
    total_vat = sum((Decimal(row["vat"]) for row in rows), start=Decimal("0"))
    issue_date = timezone.localdate()
    sequence = _next_number(invoice.store, InvoiceCounter.Kind.CORRECTION, issue_date.year)
    correction = InvoiceCorrection.objects.create(
        organization_id=invoice.organization_id,
        store=invoice.store,
        invoice=invoice,
        refund=refund,
        number=f"{settings_row.correction_prefix}/{sequence}/{issue_date.year}",
        year=issue_date.year,
        sequence=sequence,
        issue_date=issue_date,
        reason=refund.reason,
        rows=rows,
        total_net=total_gross - total_vat,
        total_vat=total_vat,
        total_gross=total_gross,
        issued_by=actor,
    )
    record_event(
        event_type="invoice.corrected",
        aggregate_type="invoice_correction",
        aggregate_id=correction.id,
        organization_id=correction.organization_id,
        store_id=correction.store_id,
        payload={
            "order_id": str(invoice.order_id),
            "invoice": invoice.number,
            "number": correction.number,
        },
    )
    return correction


def correct_refund(refund: Refund) -> InvoiceCorrection | None:
    """Issue the correction for a succeeded refund when its order has an invoice. Safe to
    repeat: a refund has at most one correction."""
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=refund.payment.order_id)
        invoice = Invoice.objects.select_related("store").filter(order=locked).first()
        if invoice is None:
            return None  # an invoice issued later corrects this refund itself
        refund = Refund.objects.get(pk=refund.pk)
        if refund.status != Refund.Status.SUCCEEDED:
            return None
        settings_row = InvoiceSettings.objects.select_for_update().get(store=invoice.store)
        return _issue_correction(invoice, refund, settings_row, actor=refund.created_by)
