"""Read a store's checkout settings, seeding defaults the first time."""

from django.db import transaction

from backend.apps.checkout import config
from backend.apps.checkout.models import CheckoutSettings, ShippingMethod


def checkout_settings(store):
    """Return the store's settings. New stores get the defaults from checkout/config.py."""
    existing = CheckoutSettings.objects.filter(store=store).first()
    if existing:
        return existing
    with transaction.atomic():
        settings_row, created = CheckoutSettings.objects.get_or_create(
            store=store, defaults=dict(config.DEFAULTS)
        )
        if created:
            ShippingMethod.objects.bulk_create(
                ShippingMethod(
                    store=store,
                    code=method.code,
                    name=method.name,
                    price=method.price,
                    free_from=method.free_from,
                    position=index,
                )
                for index, method in enumerate(config.DEFAULT_SHIPPING_METHODS)
            )
    return settings_row


def active_shipping_methods(store):
    """Active methods the store can offer (a method's carrier must be set up for it)."""
    from backend.apps.shipping.services import method_available

    checkout_settings(store)  # makes sure defaults exist
    methods = ShippingMethod.objects.filter(store=store, is_active=True)
    return [method for method in methods if method_available(method, store)]


def payment_methods(settings_row):
    """(code, label) pairs available at checkout, from the payment provider registry.
    Labels are translated by the frontend."""
    from backend.apps.payments.providers import available_providers

    return [(provider.code, provider.label) for provider in available_providers(settings_row)]
