"""OpenAPI shapes of the public checkout responses (documentation only).

The views and services build these dictionaries (see services.quote() and
api.public_order_data()); these serializers document them for /api/schema/.
"""

from typing import Any

from rest_framework import serializers

from backend.apps.orders.models import Order


def money(**kwargs: Any) -> serializers.DecimalField:
    """An amount as a decimal string, like every amount in the API."""
    return serializers.DecimalField(max_digits=14, decimal_places=2, **kwargs)


class ShippingOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    price = money()
    free_from = money(allow_null=True)
    cost = money(help_text="Cost for the current cart.")


class PaymentOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class CheckoutOptionsSerializer(serializers.Serializer):
    currency = serializers.CharField()
    checkout_available = serializers.BooleanField()
    items_total = money()
    requires_shipping = serializers.BooleanField()
    shipping_countries = serializers.ListField(child=serializers.CharField())
    shipping_methods = ShippingOptionSerializer(many=True)
    payment_methods = PaymentOptionSerializer(many=True)
    vat_rate_percent = serializers.DecimalField(max_digits=5, decimal_places=2)
    terms_version = serializers.CharField()
    terms_url = serializers.CharField()
    withdrawal_days = serializers.IntegerField()


class PublicOrderItemSerializer(serializers.Serializer):
    product_name = serializers.CharField()
    sku = serializers.CharField()
    quantity = serializers.IntegerField()
    unit_price = money()
    line_total = money()


class ShippingChoiceSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class PaymentInstructionsSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("bank_transfer", "online"))
    amount = money()
    # bank_transfer only
    recipient = serializers.CharField(required=False)
    account = serializers.CharField(required=False)
    title = serializers.CharField(required=False)
    currency = serializers.CharField(required=False)
    due_date = serializers.DateField(required=False)
    # online only
    provider = serializers.CharField(required=False)


class PublicOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    status = serializers.ChoiceField(choices=Order.Status.choices)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices)
    currency = serializers.CharField()
    email = serializers.EmailField()
    items = PublicOrderItemSerializer(many=True)
    items_total = money()
    shipping_method = ShippingChoiceSerializer(allow_null=True)
    shipping_total = money()
    tax_total = money()
    vat_rate_percent = serializers.CharField()
    total = money()
    shipping_address = serializers.DictField(allow_null=True)
    invoice_requested = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    payment = PaymentInstructionsSerializer(allow_null=True)
    can_simulate_payment = serializers.BooleanField()


class CheckoutResultSerializer(serializers.Serializer):
    order = PublicOrderSerializer()
    access_token = serializers.CharField(
        help_text="Send as X-Order-Token to read the order status later."
    )
