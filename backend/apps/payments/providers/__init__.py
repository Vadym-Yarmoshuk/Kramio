"""Payment provider interface and registry.

A provider adapter (bank transfer, a card/BLIK gateway, ...) implements PaymentProvider
and is registered once, usually in an AppConfig.ready():

    from backend.apps.payments.providers import register_provider
    register_provider(StripeProvider())

Checkout lists the providers available for a store, starts a payment with one of them,
and receives its webhooks at /api/v1/payments/webhooks/<code>/.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    from django.http import HttpRequest

    from backend.apps.checkout.models import CheckoutSettings
    from backend.apps.payments.models import Payment


class EventType:
    """Normalized provider event types that the Core acts on."""

    PAYMENT_SUCCEEDED = "payment.succeeded"
    PAYMENT_FAILED = "payment.failed"
    REFUND_SUCCEEDED = "refund.succeeded"
    REFUND_FAILED = "refund.failed"


class InvalidWebhook(Exception):
    """The webhook is not authentic or cannot be parsed. Answered with HTTP 400."""


class RefundNotSupported(Exception):
    pass


@dataclass(frozen=True)
class PaymentStart:
    """What the buyer does next after checkout."""

    #: Hosted payment page to send the buyer to (None: show instructions instead).
    redirect_url: str | None = None
    #: The provider's ID for this payment (checkout session, transaction ...).
    provider_reference: str = ""


@dataclass(frozen=True)
class ProviderEvent:
    """A webhook event translated to the Core's vocabulary."""

    #: Unique per provider. Repeated deliveries of the same event are ignored.
    event_id: str
    event_type: str
    #: Our Payment.id if the provider echoes it (metadata), else match provider_reference.
    payment_id: str | None = None
    provider_reference: str = ""
    refund_reference: str = ""
    amount: Decimal | None = None
    currency: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RefundResult:
    succeeded: bool
    provider_reference: str = ""
    #: True when the provider confirms later through a webhook (refund.succeeded).
    pending: bool = False
    failure_reason: str = ""


class PaymentProvider(ABC):
    #: Stored on Payment.provider and used in the webhook URL. Never change it.
    code: ClassVar[str]
    #: Shown at checkout (the frontend may translate it by code).
    label: ClassVar[str]
    #: Staff confirms the payment by hand (bank transfer), no webhooks.
    manual_confirmation: ClassVar[bool] = False

    def is_available(self, settings_row: CheckoutSettings) -> bool:
        """Offer this provider at checkout for a store?"""
        return True

    @abstractmethod
    def start(self, payment: Payment) -> PaymentStart:
        """Begin collecting `payment` (create a hosted session, a transfer title, ...)."""

    def instructions(self, payment: Payment) -> dict[str, Any] | None:
        """What the buyer sees while the payment is pending (see PaymentInstructions)."""
        return {
            "type": "online",
            "provider": self.code,
            "amount": str(payment.amount),
            "redirect_url": payment.redirect_url or None,
        }

    @abstractmethod
    def payment_deadline(self, payment: Payment) -> datetime:
        """After this moment an unpaid order is cancelled and its stock released."""

    def parse_webhook(self, request: HttpRequest) -> list[ProviderEvent]:
        """Verify the signature and translate the body; raise InvalidWebhook otherwise."""
        raise InvalidWebhook(f"Provider {self.code} does not send webhooks.")

    def refund(self, payment: Payment, amount: Decimal) -> RefundResult:
        """Return `amount` of a paid payment to the buyer."""
        raise RefundNotSupported(f"Provider {self.code} cannot refund.")


def buyer_return_url(payment: Payment) -> str:
    """Order status page to send the buyer back to after a hosted payment page.

    Includes the guest access token in the URL fragment, which browsers never send to
    servers. Use it as the provider's success and cancel URL.
    """
    from django.conf import settings

    from backend.apps.checkout.services import order_access_token

    order = payment.order
    return (
        f"{settings.APP_BASE_URL}/store/{order.store_id}/order/{order.id}"
        f"#token={order_access_token(order)}"
    )


_REGISTRY: dict[str, PaymentProvider] = {}


def register_provider(provider: PaymentProvider) -> None:
    existing = _REGISTRY.get(provider.code)
    if existing is not None and type(existing) is not type(provider):
        raise ValueError(f"Payment provider {provider.code!r} is already registered.")
    _REGISTRY[provider.code] = provider


def unregister_provider(code: str) -> None:
    _REGISTRY.pop(code, None)


def get_provider(code: str) -> PaymentProvider:
    try:
        return _REGISTRY[code]
    except KeyError:
        raise LookupError(f"Unknown payment provider {code!r}.") from None


def registered_providers() -> list[PaymentProvider]:
    return list(_REGISTRY.values())


def available_providers(settings_row: CheckoutSettings) -> list[PaymentProvider]:
    return [provider for provider in _REGISTRY.values() if provider.is_available(settings_row)]


def register_core_providers() -> None:
    from backend.apps.payments.providers.bank_transfer import BankTransferProvider
    from backend.apps.payments.providers.fake import FakeOnlineProvider

    register_provider(BankTransferProvider())
    register_provider(FakeOnlineProvider())
