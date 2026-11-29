"""Discount code rules: whether a code applies to a cart, and how much it takes off.

A code applies to the items of an order (gross prices, before shipping). PERCENT and AMOUNT
reduce the items total and never below zero; FREE_SHIPPING makes every shipping method
free. Free shipping thresholds of shipping methods use the items total after the discount.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q
from django.utils import timezone

from backend.apps.discounts.models import DiscountCode

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class DiscountError(Exception):
    """The code does not apply. The message is safe to show to the buyer."""


@dataclass(frozen=True)
class AppliedDiscount:
    discount: DiscountCode
    amount: Decimal  # taken off the items total
    free_shipping: bool

    @property
    def code(self) -> str:
        return self.discount.code

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "kind": self.discount.kind,
            "amount": str(self.amount),
            "free_shipping": self.free_shipping,
        }


def normalize_code(raw: str) -> str:
    return raw.strip().upper()


def find_code(store, raw: str, *, lock: bool = False) -> DiscountCode | None:
    """The store's code with this text in any case. `lock` holds the row until the end of
    the transaction, so two orders cannot pass the usage limit together."""
    code = normalize_code(raw)
    if not code:
        return None
    queryset = DiscountCode.objects.filter(store=store, code__iexact=code)
    if lock:
        queryset = queryset.select_for_update()
    return queryset.first()


def uses(discount: DiscountCode, *, email: str | None = None) -> int:
    """Orders that used the code, without cancelled ones (an expired unpaid order gives its
    use back). With `email`: only that customer's orders."""
    from backend.apps.orders.models import Order  # orders imports discounts

    orders = Order.objects.filter(discount=discount).exclude(status=Order.Status.CANCELLED)
    if email is not None:
        orders = orders.filter(customer__email=email)
    return orders.count()


def discount_amount(discount: DiscountCode, items_total: Decimal) -> Decimal:
    if discount.kind == DiscountCode.Kind.PERCENT:
        amount = (items_total * discount.value / Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    elif discount.kind == DiscountCode.Kind.AMOUNT:
        amount = discount.value
    else:
        amount = ZERO
    return min(amount, items_total).quantize(CENT)


def apply_code(
    store, raw: str, items_total: Decimal, *, email: str | None = None, lock: bool = False
) -> AppliedDiscount:
    """Check the code against the store, the date, the cart and the limits.

    Raises DiscountError with a message for the buyer. `email` enables the per-customer
    limit (known only when the order is placed).
    """
    discount = find_code(store, raw, lock=lock)
    now = timezone.now()
    if (
        discount is None
        or not discount.is_active
        or (discount.starts_at is not None and now < discount.starts_at)
        or (discount.ends_at is not None and now >= discount.ends_at)
    ):
        # One message for unknown, inactive and out-of-date codes: no hints for guessing.
        raise DiscountError("This discount code is not valid.")
    if discount.min_items_total is not None and items_total < discount.min_items_total:
        raise DiscountError(
            f"This code needs products worth at least {discount.min_items_total} "
            f"{store.default_currency}."
        )
    if discount.usage_limit is not None and uses(discount) >= discount.usage_limit:
        raise DiscountError("This discount code has been used up.")
    if (
        email is not None
        and discount.usage_limit_per_customer is not None
        and uses(discount, email=email) >= discount.usage_limit_per_customer
    ):
        raise DiscountError("You have already used this discount code.")
    return AppliedDiscount(
        discount=discount,
        amount=discount_amount(discount, items_total),
        free_shipping=discount.kind == DiscountCode.Kind.FREE_SHIPPING,
    )


def with_uses(queryset):
    """Annotate `times_used` (orders that are not cancelled) for the panel list."""
    from django.db.models import Count

    return queryset.annotate(
        times_used=Count("orders", filter=~Q(orders__status="cancelled"), distinct=True)
    )
