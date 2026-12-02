"""Payment lifecycle: start, settle, fail, retry, refund, provider events, expiry.

Locking rule: every function that changes an order's payment state holds a row lock on
the order first, then on its payment rows, so concurrent webhooks, staff actions and
the expiry job serialize on the order.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from backend.apps.events.services import record_event
from backend.apps.orders.models import Order
from backend.apps.orders.services import OrderRuleError, change_status
from backend.apps.payments.models import Payment, PaymentEvent, Refund
from backend.apps.payments.providers import (
    EventType,
    PaymentStart,
    ProviderEvent,
    RefundNotSupported,
    RefundResult,
    get_provider,
)

logger = logging.getLogger(__name__)

ZERO = Decimal("0.00")


def _event(order: Order, event_type: str, payload: dict[str, Any]) -> None:
    record_event(
        event_type=event_type,
        aggregate_type="order",
        aggregate_id=order.id,
        organization_id=order.organization_id,
        store_id=order.store_id,
        payload=payload,
    )


# --- Starting and reading payments ---------------------------------------------------


def start_payment(order: Order, provider_code: str) -> tuple[Payment, PaymentStart]:
    """Create a pending payment for the order's total and start it with the provider.

    Runs inside the caller's transaction: if the provider fails, nothing is saved.
    """
    provider = get_provider(provider_code)
    payment = Payment.objects.create(
        organization_id=order.organization_id,
        order=order,
        provider=provider.code,
        amount=order.grand_total,
        currency=order.currency,
    )
    start = provider.start(payment)
    if start.provider_reference or start.redirect_url:
        payment.provider_reference = start.provider_reference[:255]
        payment.redirect_url = start.redirect_url or ""
        payment.save(update_fields=("provider_reference", "redirect_url", "updated_at"))
    return payment, start


def pending_payment(order: Order) -> Payment | None:
    return (
        Payment.objects.select_for_update()
        .filter(order=order, status=Payment.Status.PENDING)
        .first()
    )


def payment_instructions(order: Order) -> dict[str, Any] | None:
    """What the buyer must do for the current pending payment, or None."""
    payment = order.payments.order_by("-created_at").first()
    if payment is None or payment.status != Payment.Status.PENDING:
        return None
    try:
        return get_provider(payment.provider).instructions(payment)
    except LookupError:  # a module that registered the provider was removed
        logger.warning("Payment %s uses unknown provider %s", payment.id, payment.provider)
        return None


# --- Settling ------------------------------------------------------------------------


def _settle(order: Order, payment: Payment, *, actor: Any = None, reference: str = "") -> None:
    payment.status = Payment.Status.PAID
    payment.paid_at = timezone.now()
    payment.marked_paid_by = actor
    if reference:
        payment.provider_reference = reference[:255]
    payment.save(
        update_fields=("status", "paid_at", "marked_paid_by", "provider_reference", "updated_at")
    )
    order.payment_status = Order.PaymentStatus.PAID
    order.save(update_fields=("payment_status", "updated_at"))
    _event(
        order,
        "order.paid",
        {
            "payment_id": str(payment.id),
            "provider": payment.provider,
            "amount": str(payment.amount),
            "currency": payment.currency,
        },
    )


def mark_paid(order: Order, *, actor: Any = None, reference: str = "") -> bool:
    """Staff confirms a payment (bank transfer). The caller holds a row lock on `order`.
    Idempotent for an already paid order."""
    if order.payment_status == Order.PaymentStatus.PAID:
        return False
    payment = pending_payment(order)
    if payment is None or order.status == Order.Status.CANCELLED:
        raise OrderRuleError("This order has no pending payment.")
    _settle(order, payment, actor=actor, reference=reference)
    return True


def mark_failed(order: Order, *, reason: str = "") -> None:
    payment = pending_payment(order)
    if payment is None:
        raise OrderRuleError("This order has no pending payment.")
    payment.status = Payment.Status.FAILED
    payment.provider_reference = (payment.provider_reference or reason)[:255]
    payment.save(update_fields=("status", "provider_reference", "updated_at"))
    order.payment_status = Order.PaymentStatus.FAILED
    order.save(update_fields=("payment_status", "updated_at"))
    _event(order, "payment.failed", {"payment_id": str(payment.id), "provider": payment.provider})


def retry_payment(order: Order, provider_code: str) -> tuple[Payment, PaymentStart]:
    """Start a new attempt after a failed one. The caller holds a row lock on `order`."""
    if order.status != Order.Status.CONFIRMED or order.payment_status != Order.PaymentStatus.FAILED:
        raise OrderRuleError("Only an order whose payment failed can be paid again.")
    payment, start = start_payment(order, provider_code)
    order.payment_status = Order.PaymentStatus.PENDING
    order.save(update_fields=("payment_status", "updated_at"))
    _event(order, "payment.retried", {"payment_id": str(payment.id), "provider": provider_code})
    return payment, start


# --- Provider events (webhooks) --------------------------------------------------------

DUPLICATE = "duplicate"


def _find_payment(provider_code: str, event: ProviderEvent) -> Payment | None:
    payments = Payment.objects.filter(provider=provider_code)
    if event.payment_id:
        try:
            return payments.filter(pk=event.payment_id).first()
        except ValidationError, ValueError, TypeError:  # not a UUID
            return None
    if event.provider_reference:
        return payments.filter(provider_reference=event.provider_reference).first()
    return None


def _apply_payment_event(order: Order, payment: Payment, event: ProviderEvent) -> str:
    if event.event_type == EventType.PAYMENT_SUCCEEDED:
        if event.amount != payment.amount or (event.currency or "").upper() != payment.currency:
            logger.warning(
                "Payment event amount mismatch",
                extra={"payment_id": str(payment.id), "event_id": event.event_id},
            )
            return PaymentEvent.Outcome.REJECTED
        if payment.status == Payment.Status.PAID:
            return PaymentEvent.Outcome.IGNORED
        if payment.status != Payment.Status.PENDING or order.status == Order.Status.CANCELLED:
            # The buyer paid an attempt that was already closed (expired, failed, cancelled):
            # a person must decide whether to refund or to restore the order.
            _event(order, "payment.needs_review", {"payment_id": str(payment.id)})
            return PaymentEvent.Outcome.NEEDS_REVIEW
        _settle(order, payment, reference=event.provider_reference or event.event_id)
        return PaymentEvent.Outcome.APPLIED

    if event.event_type == EventType.PAYMENT_FAILED:
        if payment.status != Payment.Status.PENDING:
            return PaymentEvent.Outcome.IGNORED
        mark_failed(order, reason=event.event_id)
        return PaymentEvent.Outcome.APPLIED

    if event.event_type in (EventType.REFUND_SUCCEEDED, EventType.REFUND_FAILED):
        refund = (
            Refund.objects.select_for_update()
            .filter(payment=payment, provider_reference=event.refund_reference)
            .first()
        )
        if refund is None or refund.status != Refund.Status.PENDING:
            return PaymentEvent.Outcome.IGNORED
        if event.event_type == EventType.REFUND_SUCCEEDED:
            _complete_refund(order, payment, refund)
        else:
            _fail_refund(refund, event.event_id)
        return PaymentEvent.Outcome.APPLIED

    return PaymentEvent.Outcome.IGNORED


def process_provider_event(provider_code: str, event: ProviderEvent) -> str:
    """Apply one authentic provider event exactly once. Returns its outcome."""
    with transaction.atomic():
        payment = _find_payment(provider_code, event)
        try:
            with transaction.atomic():
                record = PaymentEvent.objects.create(
                    provider=provider_code,
                    event_id=event.event_id[:255],
                    event_type=event.event_type[:100],
                    payment=payment,
                    organization_id=payment.organization_id if payment else None,
                    outcome=PaymentEvent.Outcome.IGNORED,
                    payload=event.payload,
                )
        except IntegrityError:
            return DUPLICATE  # already received: providers retry deliveries
        if payment is None:
            logger.warning("Payment event for an unknown payment", extra={"event": event.event_id})
            return record.outcome
        order = Order.objects.select_for_update().get(pk=payment.order_id)
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        record.outcome = _apply_payment_event(order, payment, event)
        record.save(update_fields=("outcome",))
        return record.outcome


# --- Refunds ---------------------------------------------------------------------------


def refunded_total(
    payment: Payment, statuses: tuple[str, ...] = (Refund.Status.SUCCEEDED,)
) -> Decimal:
    total = payment.refunds.filter(status__in=statuses).aggregate(total=Sum("amount"))["total"]
    return total or ZERO


def refundable_amount(payment: Payment) -> Decimal:
    """Paid amount minus refunds that succeeded or are still in progress."""
    return payment.amount - refunded_total(
        payment, (Refund.Status.SUCCEEDED, Refund.Status.PENDING)
    )


def _complete_refund(order: Order, payment: Payment, refund: Refund, reference: str = "") -> None:
    refund.status = Refund.Status.SUCCEEDED
    if reference:
        refund.provider_reference = reference[:255]
    refund.save(update_fields=("status", "provider_reference", "updated_at"))
    total = refunded_total(payment)
    full = total >= payment.amount
    if full:
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=("status", "updated_at"))
    order.payment_status = (
        Order.PaymentStatus.REFUNDED if full else Order.PaymentStatus.PARTIALLY_REFUNDED
    )
    order.save(update_fields=("payment_status", "updated_at"))
    _event(
        order,
        "payment.refunded",
        {
            "payment_id": str(payment.id),
            "refund_id": str(refund.id),
            "amount": str(refund.amount),
            "refunded_total": str(total),
            "currency": refund.currency,
            "full": full,
        },
    )


def _fail_refund(refund: Refund, reason: str) -> None:
    refund.status = Refund.Status.FAILED
    refund.failure_reason = reason[:255]
    refund.save(update_fields=("status", "failure_reason", "updated_at"))


def _paid_payment(order: Order) -> Payment | None:
    return (
        Payment.objects.select_for_update()
        .filter(order=order, status=Payment.Status.PAID)
        .order_by("-paid_at")
        .first()
    )


def request_refund(order: Order, *, amount: Decimal, reason: str, actor: Any) -> Refund:
    """Refund part or all of an order's paid payment.

    Two phases: the refund is reserved as `pending` under the order lock (so parallel
    requests cannot exceed the paid amount), the provider is called outside the
    transaction (no database lock during a network call), then the result is saved.
    """
    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        payment = _paid_payment(locked)
        if payment is None:
            raise OrderRuleError("This order has no paid payment to refund.")
        remaining = refundable_amount(payment)
        if amount <= 0 or amount > remaining:
            raise OrderRuleError(
                f"The refund must be more than 0 and at most {remaining} {payment.currency}."
            )
        refund = Refund.objects.create(
            organization_id=locked.organization_id,
            payment=payment,
            amount=amount,
            currency=payment.currency,
            reason=reason[:255],
            created_by=actor,
        )

    try:
        result = get_provider(payment.provider).refund(payment, amount)
    except RefundNotSupported as exc:
        result = RefundResult(succeeded=False, failure_reason=str(exc))
    except Exception as exc:  # noqa: BLE001 - a provider outage must not lose the refund row
        logger.exception("Refund failed at the provider", extra={"refund_id": str(refund.id)})
        # Merchants see this text; the provider's message (which can describe the
        # platform's account) stays in the server log above.
        result = RefundResult(
            succeeded=False,
            failure_reason=f"The payment provider refused the refund ({type(exc).__name__}). "
            "The platform team can see the details in the server log."[:255],
        )

    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        refund = Refund.objects.select_for_update().get(pk=refund.pk)
        if result.pending:
            refund.provider_reference = result.provider_reference[:255]
            refund.save(update_fields=("provider_reference", "updated_at"))
        elif result.succeeded:
            _complete_refund(locked, payment, refund, result.provider_reference)
        else:
            _fail_refund(refund, result.failure_reason)
    return refund


# --- Unpaid orders ----------------------------------------------------------------------


def expire_unpaid_orders(now: Any = None, batch: int = 500) -> int:
    """Cancel checkout orders whose payment deadline passed; releases reserved stock."""
    now = now or timezone.now()
    open_orders = Q(
        source=Order.Source.CHECKOUT,
        status=Order.Status.CONFIRMED,
        payment_status__in=(Order.PaymentStatus.PENDING, Order.PaymentStatus.FAILED),
    )
    cancelled = 0
    # Every open order is checked (oldest first); `batch` limits the cancellations per run.
    open_ids = Order.objects.filter(open_orders).order_by("created_at").values_list("pk", flat=True)
    for order_id in open_ids.iterator(chunk_size=500):
        if cancelled >= batch:
            break
        with transaction.atomic():
            order = (
                Order.objects.select_for_update(skip_locked=True)
                .filter(open_orders, pk=order_id)
                .first()
            )
            if order is None:
                continue  # paid or changed meanwhile, or locked by a webhook right now
            payment = order.payments.order_by("-created_at").first()
            if payment is None:
                continue
            try:
                deadline = get_provider(payment.provider).payment_deadline(payment)
            except LookupError:
                logger.warning("Unknown provider %s on order %s", payment.provider, order.id)
                continue
            if deadline > now:
                continue
            change_status(order, Order.Status.CANCELLED, actor=None)
            _event(order, "order.expired", {"source": order.source, "payment_id": str(payment.id)})
            cancelled += 1
    return cancelled
