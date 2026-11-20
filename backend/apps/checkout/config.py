"""Default checkout settings for a new store.

Each store has its own CheckoutSettings and ShippingMethod rows, edited in the panel
(Stores → Settings). The values below only seed a store the first time its checkout
settings are read. They are sample values for a Polish shop: replace them in the panel,
and have an accountant or lawyer review tax and consumer-law settings before real sales.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings

BANK_TRANSFER = "bank_transfer"
FAKE_ONLINE = "fake_online"


@dataclass(frozen=True)
class DefaultShippingMethod:
    code: str
    name: str
    price: Decimal  # gross, in the store currency
    free_from: Decimal | None  # gross items total that makes shipping free; None = never


DEFAULTS = {
    "vat_rate_percent": Decimal("23"),
    "shipping_countries": ["PL"],
    "bank_transfer_enabled": True,
    "bank_recipient": "Sample Shop Sp. z o.o., ul. Przykładowa 1, 00-001 Warszawa",
    "bank_account": "PL00 0000 0000 0000 0000 0000 0000",
    "bank_transfer_due_days": 7,
    "terms_url": "",
    "terms_version": "1",
    "withdrawal_days": 14,
}

DEFAULT_SHIPPING_METHODS = (
    DefaultShippingMethod("courier", "Courier", Decimal("16.99"), Decimal("200.00")),
    DefaultShippingMethod("parcel_locker", "Parcel locker", Decimal("12.99"), Decimal("200.00")),
)


def fake_payments_enabled():
    """The simulated online gateway exists only for local development."""
    return settings.CHECKOUT_FAKE_PAYMENTS
