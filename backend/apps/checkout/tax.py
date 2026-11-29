"""VAT in gross prices, split by rate.

Prices in Kramio are gross. An order can mix rates (for example 23% and 5%), so the VAT is
computed per rate on the sum of that rate's amounts:

- items are grouped by their rate (the product's rate, or the store's);
- an order discount is split over the rates in proportion to their gross amounts;
- shipping uses the store's rate.

ASSUMPTION (check with an accountant for your country): some tax systems tax shipping at
the rate of the goods it delivers, or split it like the discount. Change
`shipping_rate` handling here if yours does.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100")


def vat_included(gross: Decimal, rate: Decimal) -> Decimal:
    """VAT contained in a gross amount at `rate` percent, rounded to the cent."""
    return (gross * rate / (HUNDRED + rate)).quantize(CENT, rounding=ROUND_HALF_UP)


def split_discount(groups: dict[Decimal, Decimal], discount: Decimal) -> dict[Decimal, Decimal]:
    """Split `discount` over rate groups in proportion to their gross amounts.

    Shares are rounded to the cent; the largest group takes the rounding difference, so
    the shares add up to the discount exactly and no group goes below zero.
    """
    total = sum(groups.values(), start=ZERO)
    if not discount or not total:
        return {rate: ZERO for rate in groups}
    largest = max(groups, key=lambda rate: (groups[rate], rate))
    shares = {
        rate: (discount * gross / total).quantize(CENT, rounding=ROUND_HALF_UP)
        for rate, gross in groups.items()
        if rate != largest
    }
    shares[largest] = discount - sum(shares.values(), start=ZERO)
    return shares


def tax_breakdown(
    items: Iterable[tuple[Decimal, Decimal]],
    *,
    discount: Decimal = ZERO,
    shipping: Decimal = ZERO,
    shipping_rate: Decimal,
) -> list[dict[str, str]]:
    """VAT per rate for gross `items` ((rate, gross amount) pairs), a discount on the items
    and gross shipping. Rates with nothing to pay are left out; the highest rate is first."""
    groups: dict[Decimal, Decimal] = {}
    for rate, gross in items:
        groups[rate] = groups.get(rate, ZERO) + gross
    for rate, share in split_discount(groups, discount).items():
        groups[rate] -= share
    if shipping:
        groups[shipping_rate] = groups.get(shipping_rate, ZERO) + shipping
    rows = []
    for rate in sorted(groups, reverse=True):
        gross = groups[rate].quantize(CENT)
        if gross <= 0:
            continue
        vat = vat_included(gross, rate)
        rows.append(
            {
                "rate": str(rate.quantize(CENT)),
                "gross": str(gross),
                "net": str(gross - vat),
                "vat": str(vat),
            }
        )
    return rows


def total_vat(breakdown: list[dict[str, str]]) -> Decimal:
    return sum((Decimal(row["vat"]) for row in breakdown), start=ZERO)
