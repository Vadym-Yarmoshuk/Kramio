"""OpenAPI shapes of the public checkout responses (documentation only).

The views and services build these dictionaries (see services.quote() and
api.public_order_data()); these serializers document them for /api/schema/.
"""

from typing import Any

from drf_spectacular.utils import PolymorphicProxySerializer
from rest_framework import serializers

from backend.apps.discounts.models import DiscountCode
from backend.apps.orders.models import Order
from backend.apps.orders.serializers import (
    AddressSnapshotSerializer,
    PickupPointSerializer,
    TaxRowSerializer,
)
from backend.apps.shipping.serializers import ShipmentSummarySerializer


def money(**kwargs: Any) -> serializers.DecimalField:
    """An amount as a decimal string, like every amount in the API."""
    return serializers.DecimalField(max_digits=14, decimal_places=2, **kwargs)


class ShippingOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    price = money()
    free_from = money(allow_null=True)
    cost = money(help_text="Cost for the current cart.")
    pickup_point = serializers.BooleanField(
        help_text="The buyer chooses a pickup point (search: pickup-points endpoint)."
    )


class PaymentOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()


class AppliedDiscountSerializer(serializers.Serializer):
    code = serializers.CharField()
    kind = serializers.ChoiceField(choices=DiscountCode.Kind.choices)
    amount = money(help_text="Taken off the items total.")
    free_shipping = serializers.BooleanField()


class CheckoutOptionsSerializer(serializers.Serializer):
    currency = serializers.CharField()
    checkout_available = serializers.BooleanField()
    items_total = money()
    discount = AppliedDiscountSerializer(
        allow_null=True, help_text="The applied discount code, if any."
    )
    discount_total = money()
    requires_shipping = serializers.BooleanField()
    has_digital_items = serializers.BooleanField()
    shipping_countries = serializers.ListField(child=serializers.CharField())
    shipping_methods = ShippingOptionSerializer(many=True)
    payment_methods = PaymentOptionSerializer(many=True)
    vat_rate_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        help_text="The store's rate (shipping, products without one).",
    )
    vat_rates = serializers.ListField(
        child=serializers.DecimalField(max_digits=5, decimal_places=2),
        help_text="Rates of the products in the cart, highest first.",
    )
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


class BankTransferInstructionsSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("bank_transfer",))
    recipient = serializers.CharField()
    account = serializers.CharField()
    title = serializers.CharField()
    amount = money()
    currency = serializers.CharField()
    due_date = serializers.DateField()


class OnlinePaymentInstructionsSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=("online",))
    provider = serializers.CharField()
    amount = money()
    redirect_url = serializers.URLField(
        allow_null=True, help_text="Provider's hosted payment page, if it has one."
    )


# One of the two shapes, told apart by `type` (a discriminated union in TypeScript).
PaymentInstructionsSerializer = PolymorphicProxySerializer(
    component_name="PaymentInstructions",
    serializers={
        "bank_transfer": BankTransferInstructionsSerializer,
        "online": OnlinePaymentInstructionsSerializer,
    },
    resource_type_field_name="type",
    allow_null=True,
)


class PublicInvoiceCorrectionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    issue_date = serializers.DateField()
    total_gross = serializers.DecimalField(max_digits=12, decimal_places=2)


class PublicInvoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    issue_date = serializers.DateField()
    corrections = PublicInvoiceCorrectionSerializer(
        many=True, help_text="Correction invoices for refunds, oldest first."
    )


class PublicOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    status = serializers.ChoiceField(choices=Order.Status.choices)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices)
    currency = serializers.CharField()
    email = serializers.EmailField()
    items = PublicOrderItemSerializer(many=True)
    items_total = money()
    discount_code = serializers.CharField(help_text="Empty when no code was used.")
    discount_total = money()
    shipping_method = ShippingChoiceSerializer(allow_null=True)
    shipping_total = money()
    tax_total = money()
    tax_breakdown = TaxRowSerializer(many=True)
    vat_rate_percent = serializers.CharField()
    total = money()
    shipping_address = AddressSnapshotSerializer()
    pickup_point = PickupPointSerializer(
        allow_null=True, help_text="The pickup point the buyer chose, if any."
    )
    shipments = ShipmentSummarySerializer(many=True, help_text="Parcels on their way.")
    invoice_requested = serializers.BooleanField()
    invoice = PublicInvoiceSerializer(allow_null=True, help_text="Issued invoice, if any.")
    created_at = serializers.DateTimeField()
    payment = PaymentInstructionsSerializer
    can_simulate_payment = serializers.BooleanField()


class CheckoutResultSerializer(serializers.Serializer):
    order = PublicOrderSerializer()
    access_token = serializers.CharField(
        help_text="Send as X-Order-Token to read the order status later."
    )
