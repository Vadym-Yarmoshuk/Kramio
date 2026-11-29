"""Invoice and correction PDFs from their snapshots (ReportLab, A4).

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

from backend.apps.invoices.models import Invoice, InvoiceCorrection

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
        "correction_title": "Faktura korygująca nr {number}",
        "corrects": "Do faktury",
        "corrects_value": "{number} z dnia {date}",
        "reason": "Przyczyna korekty",
        "corrected_lines": "Pozycje faktury korygowanej",
        "before": "Brutto przed korektą",
        "change_net": "Korekta netto",
        "change_vat": "Korekta VAT",
        "change_gross": "Korekta brutto",
        "after": "Brutto po korekcie",
        "to_return": "Do zwrotu",
        "split_note": "Zwrot obejmuje wartość zamówienia; kwotę korekty podzielono na stawki "
        "VAT proporcjonalnie do wartości brutto pozostałej w każdej stawce.",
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
        "correction_title": "Correction invoice no. {number}",
        "corrects": "Corrects invoice",
        "corrects_value": "{number} of {date}",
        "reason": "Reason",
        "corrected_lines": "Items of the corrected invoice",
        "before": "Gross before",
        "change_net": "Change, net",
        "change_vat": "Change, VAT",
        "change_gross": "Change, gross",
        "after": "Gross after",
        "to_return": "Refunded",
        "split_note": "The refund is for the order value; the correction is split over the "
        "VAT rates in proportion to the gross amount left at each rate.",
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


def _labels(locale: str) -> dict[str, str]:
    return LABELS["pl"] if locale.lower().startswith("pl") else LABELS["en"]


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


class _Kit:
    """Styles and cell helpers shared by invoices and corrections."""

    def __init__(self, locale: str, currency: str):
        _register_fonts()
        self.labels = _labels(locale)
        self.polish = self.labels is LABELS["pl"]
        self.currency = currency
        self.base = ParagraphStyle("base", fontName="Kramio", fontSize=9, leading=12)
        self.small = ParagraphStyle(
            "small", parent=self.base, fontSize=8, leading=10, textColor=colors.grey
        )
        self.bold = ParagraphStyle("bold", parent=self.base, fontName="Kramio-Bold")
        self.title = ParagraphStyle("title", parent=self.bold, fontSize=16, leading=20)
        self.num = ParagraphStyle("num", parent=self.base, alignment=TA_RIGHT)
        self.num_bold = ParagraphStyle("num_bold", parent=self.bold, alignment=TA_RIGHT)

    def money(self, amount: str | Decimal) -> str:
        return _money(amount, self.currency, polish=self.polish)

    def text(self, value: str, style: ParagraphStyle | None = None) -> Paragraph:
        # Paragraph reads simple markup: escape what the merchant or buyer typed.
        safe = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return Paragraph(safe.replace("\n", "<br/>"), style or self.base)

    def facts(self, rows: list[tuple[str, str]]) -> Table:
        return Table(
            [[self.text(label, self.small), self.text(value)] for label, value in rows],
            colWidths=[40 * mm, 80 * mm],
            hAlign="LEFT",
        )

    def party(self, heading: str, data: dict) -> list[Paragraph]:
        labels = self.labels
        rows = [self.text(heading, self.small), self.text(data.get("name", ""), self.bold)]
        if data.get("person"):
            rows.append(self.text(data["person"]))
        rows += [self.text(line) for line in data.get("address", [])]
        if data.get("tax_id"):
            rows.append(self.text(f"{labels['tax_id']}: {data['tax_id']}"))
        if data.get("bank_account"):
            rows.append(self.text(f"{labels['bank']}: {data['bank_account']}"))
        return rows

    def parties(self, seller: dict, buyer: dict) -> Table:
        table = Table(
            [[self.party(self.labels["seller"], seller), self.party(self.labels["buyer"], buyer)]],
            colWidths=[85 * mm, 85 * mm],
        )
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return table

    def header(self, cells: list[str], first_text_columns: int = 2) -> list[Paragraph]:
        return [
            self.text(cell, self.num_bold if index >= first_text_columns else self.bold)
            for index, cell in enumerate(cells)
        ]

    def lines_table(self, lines: list[dict]) -> Table:
        labels = self.labels
        header = [labels[key] for key in ("no", "name", "quantity", "unit_gross", "rate", "gross")]
        rows = [self.header(header)]
        for number, line in enumerate(lines, start=1):
            rows.append(
                [
                    self.text(str(number)),
                    self.text(
                        _line_name(line["name"], labels)
                        + (f"\n{line['sku']}" if line["sku"] else "")
                    ),
                    self.text(str(line["quantity"]), self.num),
                    self.text(self.money(line["unit_gross"]), self.num),
                    self.text(_rate(line["rate"]), self.num),
                    self.text(self.money(line["gross"]), self.num),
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
        return table

    def ruled(self, rows: list, widths: list[float]) -> Table:
        """A table with a header row and a total row, aligned right."""
        table = Table(rows, colWidths=widths, hAlign="RIGHT")
        table.setStyle(
            TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                    ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.black),
                ]
            )
        )
        return table

    def footer(self, footer: str) -> list:
        story: list = [Spacer(1, 6 * mm), self.text(self.labels["gross_note"], self.small)]
        if footer:
            story += [Spacer(1, 3 * mm), self.text(footer, self.small)]
        return story


def _build(story: list, *, title: str, author: str) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=title,
        author=author,
        # Same bytes for the same document: no creation time in the file.
        invariant=1,
    )
    document.build(story)
    return buffer.getvalue()


def render(invoice: Invoice) -> bytes:
    kit = _Kit(invoice.locale, invoice.currency)
    labels, text, money = kit.labels, kit.text, kit.money

    story: list = [text(labels["title"].format(number=invoice.number), kit.title)]
    facts = [
        (labels["issue_date"], invoice.issue_date.isoformat()),
        (labels["sale_date"], invoice.sale_date.isoformat()),
    ]
    if invoice.place_of_issue:
        facts.append((labels["place"], invoice.place_of_issue))
    story += [Spacer(1, 4 * mm), kit.facts(facts), Spacer(1, 6 * mm)]
    story += [kit.parties(invoice.seller, invoice.buyer), Spacer(1, 8 * mm)]
    story += [kit.lines_table(invoice.lines), Spacer(1, 6 * mm)]

    summary = [kit.header([labels[key] for key in ("by_rate", "net", "vat", "gross")], 1)]
    for row in invoice.tax_breakdown:
        summary.append(
            [
                text(_rate(row["rate"])),
                text(money(row["net"]), kit.num),
                text(money(row["vat"]), kit.num),
                text(money(row["gross"]), kit.num),
            ]
        )
    summary.append(
        [
            text(labels["total"], kit.bold),
            text(money(invoice.total_net), kit.num_bold),
            text(money(invoice.total_vat), kit.num_bold),
            text(money(invoice.total_gross), kit.num_bold),
        ]
    )
    story += [kit.ruled(summary, [35 * mm, 32 * mm, 32 * mm, 32 * mm]), Spacer(1, 6 * mm)]
    story.append(text(f"{labels['to_pay']}: {money(invoice.total_gross)}", kit.title))
    if invoice.payment.get("paid_on"):
        story.append(text(labels["paid"].format(date=invoice.payment["paid_on"])))
    story += kit.footer(invoice.footer)
    return _build(story, title=invoice.number, author=invoice.seller.get("name", ""))


def render_correction(correction: InvoiceCorrection) -> bytes:
    invoice = correction.invoice
    kit = _Kit(invoice.locale, invoice.currency)
    labels, text, money = kit.labels, kit.text, kit.money

    story: list = [text(labels["correction_title"].format(number=correction.number), kit.title)]
    facts = [
        (labels["issue_date"], correction.issue_date.isoformat()),
        (
            labels["corrects"],
            labels["corrects_value"].format(
                number=invoice.number, date=invoice.issue_date.isoformat()
            ),
        ),
        (labels["sale_date"], invoice.sale_date.isoformat()),
    ]
    if invoice.place_of_issue:
        facts.append((labels["place"], invoice.place_of_issue))
    facts.append((labels["reason"], correction.reason))
    story += [Spacer(1, 4 * mm), kit.facts(facts), Spacer(1, 6 * mm)]
    story += [kit.parties(invoice.seller, invoice.buyer), Spacer(1, 8 * mm)]

    story += [text(labels["corrected_lines"], kit.bold), Spacer(1, 2 * mm)]
    story += [kit.lines_table(invoice.lines), Spacer(1, 6 * mm)]

    keys = ("by_rate", "before", "change_net", "change_vat", "change_gross", "after")
    rows = [kit.header([labels[key] for key in keys], 1)]
    for row in correction.rows:
        rows.append(
            [
                text(_rate(row["rate"])),
                text(money(row["before_gross"]), kit.num),
                text(money(row["net"]), kit.num),
                text(money(row["vat"]), kit.num),
                text(money(row["gross"]), kit.num),
                text(money(row["after_gross"]), kit.num),
            ]
        )
    rows.append(
        [
            text(labels["total"], kit.bold),
            text(""),
            text(money(correction.total_net), kit.num_bold),
            text(money(correction.total_vat), kit.num_bold),
            text(money(correction.total_gross), kit.num_bold),
            text(""),
        ]
    )
    widths = [24 * mm, 30 * mm, 29 * mm, 29 * mm, 30 * mm, 30 * mm]
    story += [kit.ruled(rows, widths), Spacer(1, 6 * mm)]
    story.append(text(f"{labels['to_return']}: {money(-correction.total_gross)}", kit.title))
    story += [Spacer(1, 3 * mm), text(labels["split_note"], kit.small)]
    story += kit.footer(invoice.footer)
    return _build(story, title=correction.number, author=invoice.seller.get("name", ""))


def filename(document: Invoice | InvoiceCorrection) -> str:
    return document.number.replace("/", "-") + ".pdf"
