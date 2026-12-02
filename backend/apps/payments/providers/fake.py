"""Test payment gateway for local development and demos (CHECKOUT_FAKE_PAYMENTS=1).

It behaves like a real online provider: payments finish through signed webhooks, so the
simulator exercises the same code path (signature check, deduplication, amount check)
as a real gateway. Never enable it in production.
"""

from __future__ import annotations

import hmac
import json
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from django.conf import settings
from django.utils.crypto import salted_hmac

from backend.apps.checkout import config
from backend.apps.payments.providers import (
    EventType,
    InvalidWebhook,
    PaymentProvider,
    PaymentStart,
    ProviderEvent,
    RefundResult,
)

if TYPE_CHECKING:
    from django.http import HttpRequest

    from backend.apps.checkout.models import CheckoutSettings
    from backend.apps.payments.models import Payment

SIGNATURE_HEADER = "X-Fake-Signature"
_SALT = "payments.fake_online.webhook"


def sign(body: bytes) -> str:
    # Signs the raw bytes, so any body (also not UTF-8) gets a signature to compare.
    return "sha256=" + salted_hmac(_SALT, body, algorithm="sha256").hexdigest()


def event_body(payment: Payment, result: str) -> dict[str, str]:
    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": EventType.PAYMENT_SUCCEEDED if result == "succeeded" else EventType.PAYMENT_FAILED,
        "payment_id": str(payment.id),
        "amount": str(payment.amount),
        "currency": payment.currency,
    }


def signed_event(payment: Payment, result: str) -> tuple[bytes, str]:
    """A webhook body and signature, as the fake gateway would send them."""
    body = json.dumps(event_body(payment, result)).encode("utf-8")
    return body, sign(body)


class FakeOnlineProvider(PaymentProvider):
    code = config.FAKE_ONLINE
    label = "Online payment (test simulator)"
    test_only = True

    def is_available(self, settings_row: CheckoutSettings) -> bool:
        return config.fake_payments_enabled()

    def start(self, payment: Payment) -> PaymentStart:
        # No redirect: the order page shows the simulator buttons instead.
        return PaymentStart(provider_reference=f"fake_{payment.id.hex}")

    def payment_deadline(self, payment: Payment) -> datetime:
        return payment.created_at + timedelta(hours=settings.ONLINE_PAYMENT_TIMEOUT_HOURS)

    def parse_webhook(self, request: HttpRequest) -> list[ProviderEvent]:
        # Defense in depth: the simulator accepts nothing outside development.
        if not config.fake_payments_enabled():
            raise InvalidWebhook("The payment simulator is disabled.")
        signature = request.headers.get(SIGNATURE_HEADER, "")
        if not hmac.compare_digest(signature, sign(request.body)):
            raise InvalidWebhook("Invalid signature.")
        try:
            data = json.loads(request.body)
            return [
                ProviderEvent(
                    event_id=str(data["id"]),
                    event_type=str(data["type"]),
                    payment_id=str(data["payment_id"]),
                    amount=Decimal(str(data["amount"])),
                    currency=str(data["currency"]),
                    payload=data,
                )
            ]
        except (ValueError, KeyError, ArithmeticError) as exc:
            raise InvalidWebhook("Malformed event.") from exc

    def refund(self, payment: Payment, amount: Decimal) -> RefundResult:
        return RefundResult(succeeded=True, provider_reference=f"fake_refund_{uuid.uuid4().hex}")
