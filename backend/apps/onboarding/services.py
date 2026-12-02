"""The getting-started checklist of one store (plan U3.17).

Every step is computed from the store's data, so nobody ticks a step by hand. The sample
data that a new store gets (the bank account and the delivery methods in
`checkout/config.py`) does not count: the merchant must replace it with their own.
"""

from __future__ import annotations

from django.db.models import Q

from backend.apps.catalog.availability import stocked_variant_ids
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.checkout import config
from backend.apps.checkout.models import CheckoutSettings, ShippingMethod
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.orders.models import Order
from backend.apps.payments.providers import available_providers
from backend.apps.stores.models import Store

STEPS = ("store", "product", "payment", "shipping", "terms", "first_order")


def checklist(store: Store) -> dict[str, bool]:
    """Step key -> done, in the order the merchant should do them."""
    settings_row = checkout_settings(store)
    return {
        "store": store.status == Store.Status.ACTIVE,
        "product": has_sellable_product(store),
        "payment": has_payment_method(settings_row),
        "shipping": has_own_shipping(store),
        "terms": bool(settings_row.terms_url.strip()),
        "first_order": Order.objects.filter(
            organization_id=store.organization_id, store=store
        ).exists(),
    }


def has_sellable_product(store: Store) -> bool:
    """An active product with an active variant, a price in the store currency and stock."""
    return (
        ProductVariant.objects.filter(
            organization_id=store.organization_id,
            status=ProductVariant.Status.ACTIVE,
            product__store=store,
            product__status=Product.Status.ACTIVE,
            prices__currency=store.default_currency,
        )
        .filter(
            Q(product__product_type=Product.Type.DIGITAL)
            | Q(id__in=stocked_variant_ids(store.organization_id))
        )
        .exists()
    )


def _letters_and_digits(value: str) -> str:
    return "".join(char for char in value if char.isalnum()).upper()


def has_payment_method(settings_row: CheckoutSettings) -> bool:
    """A provider that takes real money. The sample bank account does not count."""
    sample_account = _letters_and_digits(settings_row.bank_account) == _letters_and_digits(
        str(config.DEFAULTS["bank_account"])
    )
    for provider in available_providers(settings_row):
        if provider.test_only:
            continue
        if provider.code == config.BANK_TRANSFER and sample_account:
            continue
        return True
    return False


def has_own_shipping(store: Store) -> bool:
    """An active delivery method that is not sample data, or a store without physical goods."""
    sample = {
        (method.code, method.name, method.price, method.free_from)
        for method in config.DEFAULT_SHIPPING_METHODS
    }
    for method in ShippingMethod.objects.filter(store=store, is_active=True):
        own = (method.code, method.name, method.price, method.free_from) not in sample
        if own or method.carrier:
            return True
    products = Product.objects.filter(
        organization_id=store.organization_id, store=store, status=Product.Status.ACTIVE
    )
    return products.exists() and not products.filter(product_type=Product.Type.PHYSICAL).exists()
