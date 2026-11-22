from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django.conf import settings

from backend.apps.checkout import config
from backend.apps.payments.providers import PaymentProvider, PaymentStart, RefundResult

if TYPE_CHECKING:
    from backend.apps.checkout.models import CheckoutSettings
    from backend.apps.payments.models import Payment


class BankTransferProvider(PaymentProvider):
    """Traditional bank transfer: the buyer pays by hand, staff marks the order paid."""

    code = config.BANK_TRANSFER
    label = "Bank transfer"
    manual_confirmation = True

    def is_available(self, settings_row: CheckoutSettings) -> bool:
        return settings_row.bank_transfer_available

    def start(self, payment: Payment) -> PaymentStart:
        return PaymentStart()

    def _settings(self, payment: Payment) -> CheckoutSettings:
        from backend.apps.checkout.store_settings import checkout_settings

        return checkout_settings(payment.order.store)

    def instructions(self, payment: Payment) -> dict[str, Any]:
        settings_row = self._settings(payment)
        order = payment.order
        return {
            "type": "bank_transfer",
            "recipient": settings_row.bank_recipient,
            "account": settings_row.bank_account,
            "title": f"Order {order.number}",
            "amount": str(payment.amount),
            "currency": payment.currency,
            "due_date": (order.created_at + timedelta(days=settings_row.bank_transfer_due_days))
            .date()
            .isoformat(),
        }

    def payment_deadline(self, payment: Payment) -> datetime:
        # Transfers take time to arrive: wait a few days past the due date.
        days = self._settings(payment).bank_transfer_due_days + settings.BANK_TRANSFER_GRACE_DAYS
        return payment.created_at + timedelta(days=days)

    def refund(self, payment: Payment, amount: Decimal) -> RefundResult:
        # The merchant sends the money back by hand; the Core records the refund.
        return RefundResult(succeeded=True, provider_reference="manual")
