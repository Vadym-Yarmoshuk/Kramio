from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from backend.apps.orders.models import Customer, CustomerAddress, Order, OrderItem

CENT = Decimal("0.01")
MONEY = serializers.DecimalField(max_digits=14, decimal_places=2)


class AddressSnapshotSerializer(serializers.Serializer):
    """Address copied onto an order; empty ({}) when the customer had none."""

    source_address_id = serializers.UUIDField(required=False, help_text="Panel orders only.")
    first_name = serializers.CharField(required=False)
    last_name = serializers.CharField(required=False)
    company = serializers.CharField(required=False)
    line1 = serializers.CharField(required=False)
    line2 = serializers.CharField(required=False)
    city = serializers.CharField(required=False)
    region = serializers.CharField(required=False)
    postal_code = serializers.CharField(required=False)
    country_code = serializers.CharField(required=False)
    phone = serializers.CharField(required=False)


@extend_schema_field(AddressSnapshotSerializer)
class AddressSnapshotField(serializers.JSONField):
    """JSON stored on the order, documented with its real shape."""


class StatusChangeSerializer(serializers.Serializer):
    from_status = serializers.CharField(allow_blank=True)
    to_status = serializers.CharField()
    changed_by = serializers.CharField(help_text="Staff email, or 'customer'.")
    created_at = serializers.DateTimeField()


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ("id", "email", "first_name", "last_name", "phone", "anonymized_at", "created_at")
        read_only_fields = ("id", "anonymized_at", "created_at")

    def validate_email(self, value):
        return value.strip().lower()


class CustomerAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerAddress
        fields = (
            "id",
            "address_type",
            "first_name",
            "last_name",
            "company",
            "line1",
            "line2",
            "city",
            "region",
            "postal_code",
            "country_code",
            "phone",
            "is_default",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_country_code(self, value):
        value = value.strip().upper()
        if len(value) != 2 or not value.isalpha():
            raise serializers.ValidationError("Use a two-letter country code, such as PL.")
        return value

    def validate(self, attrs):
        for field in (
            "first_name",
            "last_name",
            "company",
            "line1",
            "line2",
            "city",
            "region",
            "postal_code",
            "phone",
        ):
            if field in attrs:
                attrs[field] = attrs[field].strip()
        return attrs


class OrderItemInputSerializer(serializers.Serializer):
    variant_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=10000)


class OrderCreateSerializer(serializers.Serializer):
    store_id = serializers.UUIDField()
    customer = CustomerSerializer()
    shipping_address_id = serializers.UUIDField(required=False, allow_null=True)
    billing_address_id = serializers.UUIDField(required=False, allow_null=True)
    items = OrderItemInputSerializer(many=True, allow_empty=False)

    def validate_customer(self, value):
        value["email"] = value["email"].strip().lower()
        return value


class TaxRowSerializer(serializers.Serializer):
    """VAT of one rate in an order (gross prices, after the discount, with shipping)."""

    rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    gross = serializers.DecimalField(max_digits=14, decimal_places=2)
    net = serializers.DecimalField(max_digits=14, decimal_places=2)
    vat = serializers.DecimalField(max_digits=14, decimal_places=2)


class PickupPointSerializer(serializers.Serializer):
    """A carrier's pickup point (parcel locker, shop), as chosen at checkout."""

    id = serializers.CharField()
    name = serializers.CharField()
    address = serializers.ListField(child=serializers.CharField())
    description = serializers.CharField(allow_blank=True)
    opening_hours = serializers.CharField(allow_blank=True)


class OrderInvoiceCorrectionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    issue_date = serializers.DateField()
    total_gross = serializers.DecimalField(max_digits=12, decimal_places=2)


class OrderInvoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    issue_date = serializers.DateField()
    corrections = OrderInvoiceCorrectionSerializer(many=True)


def invoice_summary(invoice) -> dict:
    """The invoice and its corrections, as the order shows them (panel and storefront)."""
    return {
        "id": str(invoice.id),
        "number": invoice.number,
        "issue_date": invoice.issue_date.isoformat(),
        "corrections": [
            {
                "id": str(correction.id),
                "number": correction.number,
                "issue_date": correction.issue_date.isoformat(),
                "total_gross": str(correction.total_gross),
            }
            for correction in invoice.corrections.all()
        ],
    }


def order_invoice(order):
    """The order's invoice (invoices app) or None, without importing that app here."""
    try:
        return order.invoice
    except ObjectDoesNotExist:
        return None


class OrderItemSerializer(serializers.ModelSerializer):
    variant_id = serializers.UUIDField(read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = (
            "id",
            "variant_id",
            "product_name",
            "sku",
            "product_type",
            "quantity",
            "unit_price",
            "tax_rate_percent",
            "line_total",
        )

    @extend_schema_field(MONEY)
    def get_line_total(self, item):
        # A string like every other amount in the API (never a JSON float).
        return str((item.unit_price * item.quantity).quantize(CENT))


class OrderAllocationSerializer(serializers.Serializer):
    """Stock reserved for the order in one warehouse (plan U3.6)."""

    warehouse_id = serializers.UUIDField()
    warehouse_name = serializers.CharField(source="warehouse.name")
    variant_id = serializers.UUIDField()
    sku = serializers.CharField(source="variant.sku")
    quantity = serializers.IntegerField()


class OrderSerializer(serializers.ModelSerializer):
    shipping_address = AddressSnapshotField(read_only=True)
    billing_address = AddressSnapshotField(read_only=True)
    store_id = serializers.UUIDField(read_only=True)
    warehouse_name = serializers.CharField(
        source="warehouse.name",
        read_only=True,
        allow_null=True,
        help_text="The warehouse when one holds the whole order; null when split",
    )
    allocations = OrderAllocationSerializer(many=True, read_only=True)
    customer = CustomerSerializer(read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    tax_breakdown = TaxRowSerializer(many=True, read_only=True)
    invoice = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()
    store_name = serializers.CharField(source="store.name", read_only=True)
    status_history = serializers.SerializerMethodField()
    refundable_amount = serializers.SerializerMethodField()
    digital_delivery_consent_at = serializers.DateTimeField(read_only=True, allow_null=True)
    shipping_carrier = serializers.CharField(read_only=True)
    shipping_service = serializers.CharField(read_only=True)
    pickup_point = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = (
            "id",
            "store_id",
            "store_name",
            "warehouse_name",
            "allocations",
            "customer",
            "shipping_address",
            "billing_address",
            "number",
            "status",
            "source",
            "payment_status",
            "currency",
            "items",
            "shipping_method",
            "shipping_method_name",
            "shipping_carrier",
            "shipping_service",
            "pickup_point",
            "shipping_total",
            "discount_code",
            "discount_total",
            "tax_total",
            "tax_breakdown",
            "invoice",
            "total",
            "invoice_requested",
            "buyer_tax_id",
            "digital_delivery_consent_at",
            "status_history",
            "refundable_amount",
            "created_at",
            "updated_at",
        )

    @extend_schema_field(MONEY)
    def get_refundable_amount(self, order):
        """Amount of the paid payment not refunded yet (0.00 when nothing is paid)."""
        from backend.apps.payments.models import Payment  # payments depends on orders
        from backend.apps.payments.services import refundable_amount

        payment = order.payments.filter(status=Payment.Status.PAID).order_by("-paid_at").first()
        return str(refundable_amount(payment).quantize(CENT)) if payment else "0.00"

    @extend_schema_field(PickupPointSerializer(allow_null=True))
    def get_pickup_point(self, order):
        """The pickup point the buyer chose, or null."""
        return order.pickup_point or None

    @extend_schema_field(OrderInvoiceSerializer(allow_null=True))
    def get_invoice(self, order):
        invoice = order_invoice(order)
        return invoice_summary(invoice) if invoice is not None else None

    @extend_schema_field(MONEY)
    def get_total(self, order):
        return str(order.grand_total.quantize(CENT))

    @extend_schema_field(StatusChangeSerializer(many=True))
    def get_status_history(self, order):
        return [
            {
                "from_status": change.from_status,
                "to_status": change.to_status,
                "changed_by": change.changed_by.email if change.changed_by else "customer",
                "created_at": change.created_at,
            }
            for change in order.status_history.all()
        ]
