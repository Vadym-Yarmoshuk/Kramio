"""Preview of the store's order confirmation email in the panel (plan U2.15)."""

from datetime import date, timedelta
from decimal import Decimal

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.checkout.emails import OrderSummary, order_placed
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.emails.message import render_html, render_text, single_line, store_brand
from backend.apps.emails.texts import text
from backend.apps.openapi import errors
from backend.apps.stores.api import tenant_store_or_none
from backend.apps.stores.serializers import storefront_url
from backend.apps.tenancy.permissions import tenant_permissions


class EmailPreviewSerializer(serializers.Serializer):
    subject = serializers.CharField()
    html = serializers.CharField(help_text="The HTML part; show it in a sandboxed frame.")
    text = serializers.CharField(help_text="The plain-text part.")


def sample_order(store, language: str) -> OrderSummary:
    """A made-up order with the store's currency, VAT rate, bank and return settings."""
    settings_row = checkout_settings(store)
    rate = settings_row.vat_rate_percent
    product = text(language, "preview.product")
    lines = [
        (f"{product} A", "SKU-A", 2, Decimal("59.98")),
        (f"{product} B", "SKU-B", 1, Decimal("45.00")),
    ]
    shipping = (text(language, "preview.method"), Decimal("12.00"))
    total = sum((amount for *_, amount in lines), Decimal("0")) + shipping[1]
    vat = (total * rate / (100 + rate)).quantize(Decimal("0.01"))
    payment = None
    if settings_row.bank_transfer_enabled:
        payment = {
            "type": "bank_transfer",
            "recipient": settings_row.bank_recipient,
            "account": settings_row.bank_account,
            "title": "Order 2026/000123",
            "due_date": (date.today() + timedelta(days=settings_row.bank_transfer_due_days)),
        }
    return OrderSummary(
        number="2026/000123",
        store_name=single_line(store.name),
        currency=store.default_currency,
        lines=lines,
        grand_total=total,
        tax_total=vat,
        tax_rows=[(rate, vat)],
        withdrawal_days=settings_row.withdrawal_days,
        physical=True,
        shipping=shipping,
        payment=payment,
        digital_consent_at=None,
        order_url=f"{storefront_url(store)}order/preview",
    )


@extend_schema(
    responses={200: EmailPreviewSerializer, **errors(403, 404)},
    summary="Preview the order confirmation email with a sample order",
    description=(
        "Uses the store's name, colour, logo, language, checkout settings and the seller "
        "from the invoice settings. Nothing is sent."
    ),
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def store_email_preview(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=404)
    brand = store_brand(store)
    subject, blocks = order_placed(brand, sample_order(store, brand.language))
    return Response(
        {
            "subject": subject,
            "html": render_html(brand, subject, blocks),
            "text": render_text(brand, blocks),
        }
    )
