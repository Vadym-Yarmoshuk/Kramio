"""The order confirmation email (plan U2.15), shared by the handler and the panel preview."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.apps.emails.message import Block, Brand, Button, Details, Lines, Note, Paragraph
from backend.apps.emails.message import single_line as one_line
from backend.apps.emails.texts import day, moment, money, percent, text


@dataclass
class OrderSummary:
    number: str
    store_name: str
    currency: str
    lines: list[tuple[str, str, int, Decimal]]  # name, SKU, quantity, line amount
    grand_total: Decimal
    tax_total: Decimal
    tax_rows: list[tuple[Decimal, Decimal]]  # rate, VAT amount
    withdrawal_days: int
    physical: bool
    discount: tuple[str, Decimal] | None = None
    shipping: tuple[str, Decimal] | None = None
    payment: dict | None = None
    digital_consent_at: datetime | None = None
    order_url: str | None = None


def summary_of(order) -> OrderSummary:
    from backend.apps.checkout.services import order_page_url
    from backend.apps.checkout.store_settings import checkout_settings
    from backend.apps.payments.services import payment_instructions

    items = list(order.items.all())
    rows = order.tax_breakdown or []
    return OrderSummary(
        number=order.number,
        store_name=one_line(order.store.name),
        currency=order.currency,
        lines=[
            (item.product_name, item.sku, item.quantity, item.unit_price * item.quantity)
            for item in items
        ],
        grand_total=order.grand_total,
        tax_total=order.tax_total,
        tax_rows=[(Decimal(row["rate"]), Decimal(row["vat"])) for row in rows]
        or [(order.tax_rate_percent, order.tax_total)],
        withdrawal_days=checkout_settings(order.store).withdrawal_days,
        physical=any(item.product_type == "physical" for item in items),
        discount=(one_line(order.discount_code), order.discount_total)
        if order.discount_total
        else None,
        shipping=(order.shipping_method_name, order.shipping_total)
        if order.shipping_method
        else None,
        payment=payment_instructions(order),
        digital_consent_at=order.digital_delivery_consent_at,
        order_url=order_page_url(order),
    )


def _due(value, language: str) -> str:
    """The transfer due date (ISO text from the payment provider) in the email's format."""
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            return value
    return day(value, language)


def order_placed(brand: Brand, order: OrderSummary) -> tuple[str, list[Block]]:
    lang, cur = brand.language, order.currency

    def amount(value):
        return money(value, cur, lang)

    rows = [
        (f"{name} ({sku}) × {quantity}", amount(total))
        for name, sku, quantity, total in order.lines
    ]
    if order.discount:
        code, value = order.discount
        rows.append((text(lang, "order_placed.discount", code=code), f"-{amount(value)}"))
    if order.shipping:
        method, value = order.shipping
        rows.append((text(lang, "order_placed.shipping", method=method), amount(value)))
    if len(order.tax_rows) > 1:
        rates = ", ".join(f"{percent(rate)}%: {amount(vat)}" for rate, vat in order.tax_rows)
        vat = text(lang, "order_placed.vat_many", amount=amount(order.tax_total), rates=rates)
    else:
        rate = order.tax_rows[0][0] if order.tax_rows else Decimal("0")
        vat = text(lang, "order_placed.vat_one", rate=percent(rate), amount=amount(order.tax_total))

    blocks: list[Block] = [
        Paragraph(text(lang, "order_placed.intro", number=order.number, store=order.store_name)),
        Lines(
            rows, total=(text(lang, "order_placed.total"), amount(order.grand_total)), caption=vat
        ),
    ]
    payment = order.payment
    if payment and payment["type"] == "bank_transfer":
        due = payment["due_date"]
        blocks.append(
            Details(
                [
                    (text(lang, "order_placed.recipient"), payment["recipient"]),
                    (text(lang, "order_placed.account"), payment["account"]),
                    (text(lang, "order_placed.title"), payment["title"]),
                    (text(lang, "order_placed.amount"), amount(order.grand_total)),
                    (text(lang, "order_placed.due"), _due(due, lang)),
                ],
                title=text(lang, "order_placed.transfer"),
            )
        )
        blocks.append(Paragraph(text(lang, "order_placed.ships_after_payment")))
    elif payment:
        blocks.append(Paragraph(text(lang, "order_placed.processing")))
    if order.order_url:
        blocks.append(Button(text(lang, "order_placed.view"), order.order_url))
    if order.physical:
        blocks.append(Note(text(lang, "order_placed.withdrawal", days=order.withdrawal_days)))
    if order.digital_consent_at:
        blocks.append(
            Note(
                text(
                    lang,
                    "order_placed.digital_consent",
                    when=moment(order.digital_consent_at, lang),
                )
            )
        )
    return text(lang, "order_placed.subject", number=order.number), blocks
