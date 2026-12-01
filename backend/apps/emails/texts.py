"""Email texts in English and Polish (plan U2.15).

Buyer emails use the store's language (`Store.default_locale`: Polish for `pl-*`, English
otherwise), like the invoice PDFs. Emails to merchants use `PANEL_EMAIL_LANGUAGE`.
To add a language, add a dictionary with the same keys; a test checks the keys.

Values are `str.format` templates. The renderer escapes them for HTML, so they are plain
text, never markup.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        # Layout
        "footer.reason": "You get this email because of an order at {store}.",
        "footer.seller": "Seller",
        "footer.tax_id": "Tax ID",
        "footer.visit": "Visit the store",
        # Order received
        "order_placed.subject": "Order {number} received",
        "order_placed.intro": "Thank you for your order {number} at {store}.",
        "order_placed.discount": "Discount ({code})",
        "order_placed.shipping": "Shipping ({method})",
        "order_placed.total": "Total",
        "order_placed.vat_one": "includes {rate}% VAT: {amount}",
        "order_placed.vat_many": "includes VAT: {amount} ({rates})",
        "order_placed.transfer": "Please pay by bank transfer:",
        "order_placed.recipient": "Recipient",
        "order_placed.account": "Account",
        "order_placed.title": "Title",
        "order_placed.amount": "Amount",
        "order_placed.due": "Pay by",
        "order_placed.ships_after_payment": "We ship physical items after the payment arrives.",
        "order_placed.processing": (
            "Your payment is being processed. We will email you when it is confirmed."
        ),
        "order_placed.withdrawal": (
            "You can withdraw from the purchase of physical goods within {days} days of "
            "receiving them, as described in the store terms."
        ),
        "order_placed.digital_consent": (
            "Digital products: at checkout you asked us to deliver them at once and "
            "acknowledged that you lose the right of withdrawal for them when the delivery "
            "starts (confirmed {when} UTC)."
        ),
        "order_placed.view": "View your order",
        # Payment received
        "order_paid.subject": "Payment received for order {number}",
        "order_paid.body": "We have received {amount} for order {number}.",
        "order_paid.will_ship": "We will let you know when it ships.",
        # Shipped
        "order_shipped.subject": "Order {number} has shipped",
        "order_shipped.body": (
            "Good news: your order {number} from {store} is on its way ({method})."
        ),
        "order_shipped.method": "shipping",
        "order_shipped.track": "Track parcel {tracking}",
        "order_shipped.tracking": "Tracking number: {tracking}",
        # Ready for pickup
        "pickup_ready.subject": "Order {number} is ready for pickup",
        "pickup_ready.body": "Your parcel from {store} (order {number}) is waiting for you.",
        "pickup_ready.body_at": (
            "Your parcel from {store} (order {number}) is waiting for you at {place}."
        ),
        "pickup_ready.code": "The carrier sends the pickup code to your phone or email.",
        # Cancelled (not paid in time)
        "order_expired.subject": "Order {number} was cancelled",
        "order_expired.body": (
            "We did not receive the payment for order {number} in time, so it was cancelled "
            "and the items were released. You are welcome to order again."
        ),
        # Refund
        "refund.subject": "Refund for order {number}",
        "refund.body": "We have refunded {amount} for order {number}.",
        # Digital downloads
        "downloads.subject": "Your downloads for order {number}",
        "downloads.intro": "Your files from {store} are ready:",
        "downloads.limit": "{count} downloads",
        "downloads.until": "until {date}",
        "downloads.open": "Open your order page",
        "downloads.private": (
            "Keep this link private: anyone with it can see the order and its downloads."
        ),
        # Invoices
        "invoice.subject": "Invoice {number} – {store}",
        "invoice.body": "Your invoice {number} for order {order} at {store} is attached.",
        "correction.subject": "Correction invoice {number} – {store}",
        "correction.body": (
            "Your refund for order {order} at {store} corrects invoice {invoice}. "
            "The correction invoice {number} is attached."
        ),
        # Preview in the panel
        "preview.product": "Sample product",
        "preview.method": "Courier",
        # Merchants
        "invitation.subject": "You are invited to join {organization}",
        "invitation.body": "You are invited to join {organization} as {role}.",
        "invitation.accept": "Accept the invitation",
        "invitation.note": (
            "Sign in with this email address ({email}). The link expires on {expires} and "
            "works only once. If you did not expect this invitation, you can ignore this email."
        ),
        "webhook_off.subject": "A webhook endpoint was switched off",
        "webhook_off.body": (
            "Requests to {url} failed for {days} days, so {app} stopped sending webhooks to it."
        ),
        "webhook_off.fix": (
            "Fix the receiver, then switch the endpoint on again in the panel: Organization → "
            "Webhooks. Events from the stop are not sent again automatically; you can resend "
            "failed deliveries from the list."
        ),
        "webhook_off.open": "Open the panel",
    },
    "pl": {
        "footer.reason": "Otrzymujesz tę wiadomość w związku z zamówieniem w sklepie {store}.",
        "footer.seller": "Sprzedawca",
        "footer.tax_id": "NIP",
        "footer.visit": "Przejdź do sklepu",
        "order_placed.subject": "Otrzymaliśmy zamówienie {number}",
        "order_placed.intro": "Dziękujemy za zamówienie {number} w sklepie {store}.",
        "order_placed.discount": "Rabat ({code})",
        "order_placed.shipping": "Dostawa ({method})",
        "order_placed.total": "Razem",
        "order_placed.vat_one": "w tym VAT {rate}%: {amount}",
        "order_placed.vat_many": "w tym VAT: {amount} ({rates})",
        "order_placed.transfer": "Prosimy o przelew:",
        "order_placed.recipient": "Odbiorca",
        "order_placed.account": "Numer konta",
        "order_placed.title": "Tytuł",
        "order_placed.amount": "Kwota",
        "order_placed.due": "Termin płatności",
        "order_placed.ships_after_payment": "Produkty fizyczne wysyłamy po otrzymaniu wpłaty.",
        "order_placed.processing": (
            "Płatność jest w trakcie realizacji. Wyślemy wiadomość, gdy ją potwierdzimy."
        ),
        "order_placed.withdrawal": (
            "Od zakupu towarów fizycznych możesz odstąpić w ciągu {days} dni od ich "
            "otrzymania, zgodnie z regulaminem sklepu."
        ),
        "order_placed.digital_consent": (
            "Produkty cyfrowe: przy składaniu zamówienia zażądano ich natychmiastowego "
            "dostarczenia i potwierdzono, że prawo odstąpienia od umowy dla tych produktów "
            "wygasa z chwilą rozpoczęcia dostarczania (potwierdzenie: {when} UTC)."
        ),
        "order_placed.view": "Zobacz zamówienie",
        "order_paid.subject": "Otrzymaliśmy płatność za zamówienie {number}",
        "order_paid.body": "Otrzymaliśmy {amount} za zamówienie {number}.",
        "order_paid.will_ship": "Wyślemy wiadomość, gdy nadamy paczkę.",
        "order_shipped.subject": "Zamówienie {number} zostało wysłane",
        "order_shipped.body": (
            "Dobra wiadomość: zamówienie {number} ze sklepu {store} jest w drodze ({method})."
        ),
        "order_shipped.method": "dostawa",
        "order_shipped.track": "Śledź przesyłkę {tracking}",
        "order_shipped.tracking": "Numer przesyłki: {tracking}",
        "pickup_ready.subject": "Zamówienie {number} czeka na odbiór",
        "pickup_ready.body": "Paczka ze sklepu {store} (zamówienie {number}) czeka na odbiór.",
        "pickup_ready.body_at": (
            "Paczka ze sklepu {store} (zamówienie {number}) czeka na odbiór w punkcie {place}."
        ),
        "pickup_ready.code": "Przewoźnik wyśle kod odbioru SMS-em lub e-mailem.",
        "order_expired.subject": "Zamówienie {number} zostało anulowane",
        "order_expired.body": (
            "Nie otrzymaliśmy na czas płatności za zamówienie {number}. Zamówienie zostało "
            "anulowane, a produkty wróciły do sprzedaży. Zapraszamy do ponownych zakupów."
        ),
        "refund.subject": "Zwrot za zamówienie {number}",
        "refund.body": "Zwróciliśmy {amount} za zamówienie {number}.",
        "downloads.subject": "Pliki do pobrania z zamówienia {number}",
        "downloads.intro": "Twoje pliki ze sklepu {store} są gotowe:",
        "downloads.limit": "liczba pobrań: {count}",
        "downloads.until": "do {date}",
        "downloads.open": "Otwórz stronę zamówienia",
        "downloads.private": (
            "Nie udostępniaj tego linku: każda osoba, która go ma, widzi zamówienie i pliki."
        ),
        "invoice.subject": "Faktura {number} – {store}",
        "invoice.body": (
            "W załączniku jest faktura {number} do zamówienia {order} w sklepie {store}."
        ),
        "correction.subject": "Faktura korygująca {number} – {store}",
        "correction.body": (
            "Zwrot za zamówienie {order} w sklepie {store} koryguje fakturę {invoice}. "
            "W załączniku jest faktura korygująca {number}."
        ),
        "preview.product": "Przykładowy produkt",
        "preview.method": "Kurier",
        "invitation.subject": "Zaproszenie do organizacji {organization}",
        "invitation.body": "Zapraszamy Cię do organizacji {organization} w roli: {role}.",
        "invitation.accept": "Przyjmij zaproszenie",
        "invitation.note": (
            "Zaloguj się tym adresem e-mail ({email}). Link wygasa {expires} i działa tylko "
            "raz. Jeśli nie oczekujesz tego zaproszenia, zignoruj tę wiadomość."
        ),
        "webhook_off.subject": "Endpoint webhooków został wyłączony",
        "webhook_off.body": (
            "Żądania do {url} kończyły się błędem przez {days} dni, dlatego {app} przestał "
            "wysyłać do niego webhooki."
        ),
        "webhook_off.fix": (
            "Napraw odbiorcę, a potem włącz endpoint w panelu: Organizacja → Webhooki. "
            "Zdarzenia z czasu przerwy nie są wysyłane ponownie automatycznie; nieudane "
            "dostarczenia możesz wysłać ponownie z listy."
        ),
        "webhook_off.open": "Otwórz panel",
    },
}

LANGUAGES = tuple(TEXTS)


def language_of(locale: str | None) -> str:
    """`pl-PL` → "pl"; every other locale → "en" (the same rule as the invoice PDFs)."""
    return "pl" if (locale or "").lower().startswith("pl") else "en"


def text(language: str, key: str, **values) -> str:
    template = TEXTS.get(language, TEXTS["en"])[key]
    return template.format(**values) if values else template


def money(amount, currency: str, language: str) -> str:
    """`1234.5, PLN` → `1234.50 PLN` (English) or `1 234,50 PLN` (Polish)."""
    value = Decimal(amount).quantize(Decimal("0.01"))
    if language == "pl":
        whole, _, cents = f"{value:,.2f}".partition(".")
        return f"{whole.replace(',', ' ')},{cents} {currency}"
    return f"{value:.2f} {currency}"


def day(value: date | datetime, language: str) -> str:
    return value.strftime("%d.%m.%Y" if language == "pl" else "%Y-%m-%d")


def moment(value: datetime, language: str) -> str:
    return value.strftime("%d.%m.%Y %H:%M" if language == "pl" else "%Y-%m-%d %H:%M")


def percent(rate) -> str:
    """`23.00` → `23`, `5.50` → `5.5`."""
    return format(Decimal(rate).normalize(), "f")
