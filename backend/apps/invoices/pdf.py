"""Invoice PDF from an Invoice snapshot (ReportLab, A4).

The PDF is drawn again on every download from the stored snapshot, so it always shows the
same content. Labels follow the store's locale: Polish for `pl-*`, English otherwise.
"""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.apps.invoices.models import Invoice

LABELS = {
    "pl": {
        "title": "Faktura VAT nr {number}",
        "issue_date": "Data wystawienia",
        "sale_date": "Data sprzedaży",
        "place": "Miejsce wystawienia",
        "seller": "Sprzedawca",
        "buyer": "Nabywca",
        "tax_id": "NIP",
        "bank": "Rachunek",
        "no": "Lp.",
        "name": "Nazwa",
        "quantity": "Ilość",
        "unit_gross": "Cena brutto",
        "rate": "VAT",
        "gross": "Wartość brutto",
        "by_rate": "Stawka VAT",
        "net": "Netto",
        "vat": "VAT",
        "total": "Razem",
        "to_pay": "Razem do zapłaty",
        "paid": "Zapłacono {date}",
        "discount": "Rabat {code}",
        "shipping": "Dostawa: {name}",
        "gross_note": "Kwoty VAT obliczono od wartości brutto według stawek.",
    },
    "en": {
        "title": "VAT invoice no. {number}",
        "issue_date": "Issue date",
        "sale_date": "Date of sale",
        "place": "Place of issue",
        "seller": "Seller",
        "buyer": "Buyer",
        "tax_id": "Tax ID",
        "bank": "Bank account",
        "no": "No.",
        "name": "Item",
        "quantity": "Qty",
        "unit_gross": "Unit price (gross)",
        "rate": "VAT",
        "gross": "Gross amount",
        "by_rate": "VAT rate",
        "net": "Net",
        "vat": "VAT",
        "total": "Total",
        "to_pay": "Total",
        "paid": "Paid on {date}",
        "discount": "Discount {code}",
        "shipping": "Delivery: {name}",
        "gross_note": "VAT is computed from the gross amounts per rate.",
    },
}

_FONTS_READY = False


def _register_fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    font_dir = Path(settings.INVOICE_FONT_DIR)
    regular, bold = font_dir / "DejaVuSans.ttf", font_dir / "DejaVuSans-Bold.ttf"
    if not regular.exists() or not bold.exists():
        raise ImproperlyConfigured(
            f"Invoice fonts not found in {font_dir}. Install fonts-dejavu-core or set "
            "INVOICE_FONT_DIR to a folder with DejaVuSans.ttf and DejaVuSans-Bold.ttf."
        )
    pdfmetrics.registerFont(TTFont("Kramio", str(regular)))
    pdfmetrics.registerFont(TTFont("Kramio-Bold", str(bold)))
    _FONTS_READY = True


def _labels(invoice: Invoice) -> dict[str, str]:
    return LABELS["pl"] if invoice.locale.lower().startswith("pl") else LABELS["en"]


def _money(amount: str | Decimal, currency: str, *, polish: bool) -> str:
    """1 234.50 PLN, or 1 234,50 PLN in Polish (a no-break space between thousands)."""
    text = f"{Decimal(amount):,.2f}"
    if polish:
        text = text.replace(",", " ").replace(".", ",")
    else:
        text = text.replace(",", " ")
    return f"{text} {currency}"


def _rate(rate: str) -> str:
    return f"{Decimal(rate).normalize():f}%"


def _line_name(name: str, labels: dict[str, str]) -> str:
    if name.startswith("discount:"):
        return labels["discount"].format(code=name.removeprefix("discount:"))
    if name.startswith("shipping:"):
        return labels["shipping"].format(name=name.removeprefix("shipping:"))
    return name


def render(invoice: Invoice) -> bytes:
    _register_fonts()
    labels = _labels(invoice)
    base = ParagraphStyle("base", fontName="Kramio", fontSize=9, leading=12)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=10, textColor=colors.grey)
    bold = ParagraphStyle("bold", parent=base, fontName="Kramio-Bold")
    title = ParagraphStyle("title", parent=bold, fontSize=16, leading=20)
    num = ParagraphStyle("num", parent=base, alignment=TA_RIGHT)
    num_bold = ParagraphStyle("num_bold", parent=bold, alignment=TA_RIGHT)
    polish = labels is LABELS["pl"]

    def money(amount: str | Decimal) -> str:
        return _money(amount, invoice.currency, polish=polish)

    def text(value: str, style: ParagraphStyle = base) -> Paragraph:
        # Paragraph reads simple markup: escape what the merchant or buyer typed.
        safe = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Paragraph(safe.replace("\n", "<br/>"), style)

    story = [text(labels["title"].format(number=invoice.number), title), Spacer(1, 4 * mm)]
    dates = [
        [text(labels["issue_date"], small), text(invoice.issue_date.isoformat())],
        [text(labels["sale_date"], small), text(invoice.sale_date.isoformat())],
    ]
    if invoice.place_of_issue:
        dates.append([text(labels["place"], small), text(invoice.place_of_issue)])
    story += [Table(dates, colWidths=[40 * mm, 60 * mm], hAlign="LEFT"), Spacer(1, 6 * mm)]

    def party(heading: str, data: dict) -> list[Paragraph]:
        rows = [text(heading, small), text(data.get("name", ""), bold)]
        if data.get("person"):
            rows.append(text(data["person"]))
        rows += [text(line) for line in data.get("address", [])]
        if data.get("tax_id"):
            rows.append(text(f"{labels['tax_id']}: {data['tax_id']}"))
        if data.get("bank_account"):
            rows.append(text(f"{labels['bank']}: {data['bank_account']}"))
        return rows

    parties = Table(
        [[party(labels["seller"], invoice.seller), party(labels["buyer"], invoice.buyer)]],
        colWidths=[85 * mm, 85 * mm],
    )
    parties.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [parties, Spacer(1, 8 * mm)]

    header = [labels[key] for key in ("no", "name", "quantity", "unit_gross", "rate", "gross")]
    rows = [[text(cell, num_bold if index >= 2 else bold) for index, cell in enumerate(header)]]
    for number, line in enumerate(invoice.lines, start=1):
        rows.append(
            [
                text(str(number)),
                text(
                    _line_name(line["name"], labels) + (f"\n{line['sku']}" if line["sku"] else "")
                ),
                text(str(line["quantity"]), num),
                text(money(line["unit_gross"]), num),
                text(_rate(line["rate"]), num),
                text(money(line["gross"]), num),
            ]
        )
    table = Table(
        rows, colWidths=[10 * mm, 70 * mm, 15 * mm, 28 * mm, 15 * mm, 32 * mm], repeatRows=1
    )
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story += [table, Spacer(1, 6 * mm)]

    summary = [
        [
            text(labels["by_rate"], bold),
            text(labels["net"], num_bold),
            text(labels["vat"], num_bold),
            text(labels["gross"], num_bold),
        ]
    ]
    for row in invoice.tax_breakdown:
        summary.append(
            [
                text(_rate(row["rate"])),
                text(money(row["net"]), num),
                text(money(row["vat"]), num),
                text(money(row["gross"]), num),
            ]
        )
    summary.append(
        [
            text(labels["total"], bold),
            text(money(invoice.total_net), num_bold),
            text(money(invoice.total_vat), num_bold),
            text(money(invoice.total_gross), num_bold),
        ]
    )
    summary_table = Table(summary, colWidths=[35 * mm, 32 * mm, 32 * mm, 32 * mm], hAlign="RIGHT")
    summary_table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.black),
            ]
        )
    )
    story += [summary_table, Spacer(1, 6 * mm)]
    story.append(text(f"{labels['to_pay']}: {money(invoice.total_gross)}", title))
    if invoice.payment.get("paid_on"):
        story.append(text(labels["paid"].format(date=invoice.payment["paid_on"])))
    story += [Spacer(1, 6 * mm), text(labels["gross_note"], small)]
    if invoice.footer:
        story += [Spacer(1, 3 * mm), text(invoice.footer, small)]

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=invoice.number,
        author=invoice.seller.get("name", ""),
        # Same bytes for the same invoice: no creation time in the file.
        invariant=1,
    )
    document.build(story)
    return buffer.getvalue()


def filename(invoice: Invoice) -> str:
    return invoice.number.replace("/", "-") + ".pdf"
