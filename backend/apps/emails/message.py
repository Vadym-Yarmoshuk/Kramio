"""Branded HTML emails with a plain-text part (plan U2.15).

A handler builds the content as a list of blocks; `send()` renders the same blocks as
HTML (`templates/emails/message.html`, inline styles, table layout for email clients)
and as plain text. Values are escaped by the template, so store and product names can
never add markup.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from email.utils import formataddr, parseaddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from backend.apps.emails.texts import language_of, text

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_COLOR = "#111111"


# --- Content blocks ------------------------------------------------------------------


@dataclass(frozen=True)
class Paragraph:
    text: str
    kind: str = "paragraph"


@dataclass(frozen=True)
class Note:
    """Smaller, quieter text (legal notes, hints)."""

    text: str
    kind: str = "note"


@dataclass(frozen=True)
class Lines:
    """Order lines: (label, amount) rows and an optional total row with a caption."""

    rows: Sequence[tuple[str, str]]
    total: tuple[str, str] | None = None
    caption: str = ""
    kind: str = "lines"


@dataclass(frozen=True)
class Details:
    """Label: value pairs (bank transfer data)."""

    rows: Sequence[tuple[str, str]]
    title: str = ""
    kind: str = "details"


@dataclass(frozen=True)
class Button:
    label: str
    url: str
    kind: str = "button"


Block = Paragraph | Note | Lines | Details | Button


# --- Brand ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Brand:
    """Who the email comes from: a store (buyer emails) or the platform (merchants)."""

    name: str
    language: str
    color: str = DEFAULT_COLOR
    logo_url: str | None = None
    home_url: str = ""
    home_label: str = ""
    footer: Sequence[str] = field(default_factory=tuple)

    @property
    def on_color(self) -> str:
        """Black or white, whichever has more contrast on the brand colour (WCAG)."""
        luminance = _luminance(self.color)
        return "#000000" if (luminance + 0.05) / 0.05 > 1.05 / (luminance + 0.05) else "#ffffff"


def _luminance(color: str) -> float:
    channels = []
    for index in (1, 3, 5):
        value = int(color[index : index + 2], 16) / 255
        channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def single_line(value) -> str:
    return " ".join(str(value).split())


def store_brand(store) -> Brand:
    """The store's name, colour, logo, language and seller data (invoice settings)."""
    from backend.apps.invoices.models import InvoiceSettings
    from backend.apps.stores.serializers import store_logo_url, storefront_url

    language = language_of(store.default_locale)
    name = single_line(store.name)
    logo = store_logo_url(store)
    footer = [text(language, "footer.reason", store=name)]
    seller = InvoiceSettings.objects.filter(store=store).first()
    if seller is not None and seller.seller_name.strip():
        footer.append(f"{text(language, 'footer.seller')}: {single_line(seller.seller_name)}")
        if seller.seller_address.strip():
            footer.append(
                ", ".join(
                    line.strip() for line in seller.seller_address.splitlines() if line.strip()
                )
            )
        if seller.seller_tax_id.strip():
            footer.append(f"{text(language, 'footer.tax_id')}: {single_line(seller.seller_tax_id)}")
    return Brand(
        name=name,
        language=language,
        color=store.primary_color if HEX_COLOR.match(store.primary_color or "") else DEFAULT_COLOR,
        logo_url=f"{settings.STOREFRONT_BASE_URL}{logo}" if logo else None,
        home_url=storefront_url(store),
        home_label=text(language, "footer.visit"),
        footer=tuple(footer),
    )


def platform_brand() -> Brand:
    """Emails to merchants: the product name (`APP_NAME`) and the panel address."""
    return Brand(
        name=settings.APP_NAME,
        language=language_of(settings.PANEL_EMAIL_LANGUAGE),
        home_url=settings.APP_BASE_URL,
    )


# --- Rendering and sending -----------------------------------------------------------


def _safe(blocks: Iterable[Block]) -> list[Block]:
    """Buttons only to http(s) addresses; any other link (for example from a carrier's
    tracking data) is shown as text, never as a clickable `javascript:` link."""
    return [
        Paragraph(f"{block.label}: {block.url}")
        if isinstance(block, Button) and not block.url.lower().startswith(("https://", "http://"))
        else block
        for block in blocks
    ]


def render_text(brand: Brand, blocks: Iterable[Block]) -> str:
    parts: list[str] = []
    for block in _safe(blocks):
        if isinstance(block, Paragraph | Note):
            parts.append(block.text)
        elif isinstance(block, Lines):
            rows = [f"- {label}: {amount}" for label, amount in block.rows]
            if block.total:
                total = f"{block.total[0]}: {block.total[1]}"
                rows += ["", f"{total} ({block.caption})" if block.caption else total]
            parts.append("\n".join(rows))
        elif isinstance(block, Details):
            rows = [f"{label}: {value}" for label, value in block.rows]
            parts.append("\n".join([block.title, *rows] if block.title else rows))
        elif isinstance(block, Button):
            parts.append(f"{block.label}:\n{block.url}")
    footer = [brand.name, brand.home_url, *brand.footer]
    return "\n\n".join(parts) + "\n\n-- \n" + "\n".join(line for line in footer if line) + "\n"


def render_html(brand: Brand, subject: str, blocks: Iterable[Block]) -> str:
    return render_to_string(
        "emails/message.html",
        {"brand": brand, "subject": subject, "blocks": _safe(blocks)},
    )


def sender(brand: Brand) -> str:
    """`DEFAULT_FROM_EMAIL` with the brand as the display name ("Kawiarnia <no-reply@…>")."""
    _, address = parseaddr(settings.DEFAULT_FROM_EMAIL)
    return formataddr((brand.name, address)) if address else settings.DEFAULT_FROM_EMAIL


def send(
    brand: Brand,
    *,
    to: Sequence[str],
    subject: str,
    blocks: Sequence[Block],
    attachments: Iterable[tuple[str, bytes, str]] = (),
) -> None:
    subject = single_line(subject)
    message = EmailMultiAlternatives(
        subject=subject,
        body=render_text(brand, blocks),
        from_email=sender(brand),
        to=list(to),
    )
    message.attach_alternative(render_html(brand, subject, blocks), "text/html")
    for filename, content, mimetype in attachments:
        message.attach(filename, content, mimetype)
    message.send()
