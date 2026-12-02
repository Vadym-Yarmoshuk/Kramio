import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.querysets import TenantManager


class Customer(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="customers"
    )
    email = models.EmailField()
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    # Set when the personal data was erased (GDPR, backend/apps/privacy); orders stay.
    anonymized_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "email"), name="customer_unique_org_email"
            )
        ]
        indexes = [models.Index(fields=("organization", "last_name", "first_name"))]


class CustomerAddress(models.Model):
    class Type(models.TextChoices):
        BILLING = "billing", "Billing"
        SHIPPING = "shipping", "Shipping"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="addresses")
    address_type = models.CharField(max_length=20, choices=Type.choices)
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150, blank=True)
    company = models.CharField(max_length=255, blank=True)
    line1 = models.CharField(max_length=255)
    line2 = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=150)
    region = models.CharField(max_length=150, blank=True)
    postal_code = models.CharField(max_length=32)
    country_code = models.CharField(max_length=2)
    phone = models.CharField(max_length=40, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("customer", "address_type"),
                condition=models.Q(is_default=True),
                name="customer_one_default_address_per_type",
            )
        ]
        indexes = [models.Index(fields=("customer", "address_type", "is_default"))]


class Order(models.Model):
    objects = TenantManager()

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CONFIRMED = "confirmed", "Confirmed"
        PROCESSING = "processing", "Processing"
        SHIPPED = "shipped", "Shipped"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    class Source(models.TextChoices):
        PANEL = "panel", "Merchant panel"
        CHECKOUT = "checkout", "Storefront checkout"

    class PaymentStatus(models.TextChoices):
        NOT_REQUIRED = "not_required", "Not tracked"
        PENDING = "pending", "Awaiting payment"
        PAID = "paid", "Paid"
        FAILED = "failed", "Payment failed"
        CANCELLED = "cancelled", "Payment cancelled"
        REFUNDED = "refunded", "Refunded"
        PARTIALLY_REFUNDED = "partially_refunded", "Partially refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="orders")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="orders")
    warehouse = models.ForeignKey(
        "catalog.Warehouse",
        on_delete=models.PROTECT,
        related_name="orders",
        null=True,
        blank=True,
    )
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    shipping_address = models.JSONField(default=dict, blank=True)
    billing_address = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    currency = models.CharField(max_length=3)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.PANEL)
    payment_status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.NOT_REQUIRED
    )
    # Checkout snapshot. Item prices and shipping are gross; tax_total is the VAT they include.
    # tax_rate_percent is the store's rate (used for shipping); items keep their own rates.
    # tax_breakdown: [{"rate", "gross", "net", "vat"}] per rate, after the discount.
    shipping_method = models.CharField(max_length=50, blank=True)
    # Snapshots: the store may rename methods or change its VAT rate later.
    shipping_method_name = models.CharField(max_length=100, blank=True)
    # The method's carrier and service at checkout (empty: no carrier integration) and the
    # pickup point the buyer chose (id, name, address), for parcel lockers and similar.
    shipping_carrier = models.CharField(max_length=50, blank=True)
    shipping_service = models.CharField(max_length=50, blank=True)
    pickup_point = models.JSONField(default=dict, blank=True)
    # The buyer account that placed the order in the storefront (null: a guest).
    buyer_account = models.ForeignKey(
        "buyers.BuyerAccount",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    tax_rate_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    shipping_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Discount code used at checkout: a snapshot of the code and the amount taken off the
    # items. The link counts the code's uses. RESTRICT: a used code cannot be deleted on
    # its own, but deleting the whole organization (orders and codes together) works.
    discount = models.ForeignKey(
        "discounts.DiscountCode",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="orders",
    )
    discount_code = models.CharField(max_length=40, blank=True)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_breakdown = models.JSONField(default=list, blank=True)
    invoice_requested = models.BooleanField(default=False)
    buyer_tax_id = models.CharField(max_length=20, blank=True)
    terms_version = models.CharField(max_length=50, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    # EU consumer law: the buyer asked for immediate delivery of digital content and
    # acknowledged losing the right of withdrawal once the delivery starts.
    digital_delivery_consent_at = models.DateTimeField(null=True, blank=True)
    checkout_idempotency_key = models.CharField(max_length=100, blank=True)
    cart = models.ForeignKey(
        "carts.Cart", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=("organization", "status", "created_at"))]
        constraints = [
            models.UniqueConstraint(
                fields=("store", "checkout_idempotency_key"),
                condition=~models.Q(checkout_idempotency_key=""),
                name="order_unique_checkout_idempotency_key",
            ),
            models.CheckConstraint(
                condition=models.Q(discount_total__gte=0), name="order_discount_nonnegative"
            ),
        ]

    @property
    def number(self) -> str:
        """Short reference for customers and bank transfer titles."""
        return self.id.hex[:10].upper()

    @property
    def items_total(self):
        return sum((item.unit_price * item.quantity for item in self.items.all()), start=0)

    @property
    def grand_total(self):
        return self.items_total - self.discount_total + self.shipping_total


class OrderItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT, related_name="order_items"
    )
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=100)
    product_type = models.CharField(
        max_length=20,
        choices=(("physical", "Physical"), ("digital", "Digital")),
        default="physical",
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    tax_rate_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="order_item_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0), name="order_item_price_nonnegative"
            ),
        ]


class OrderAllocation(models.Model):
    """Stock of one variant reserved for an order in one warehouse (plan U3.6).

    An order takes everything from one warehouse when one has it all, otherwise its lines
    are split over warehouses by priority. Shipping deducts the allocated stock;
    cancelling releases it and deletes the rows.
    """

    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="allocations")
    warehouse = models.ForeignKey(
        "catalog.Warehouse", on_delete=models.PROTECT, related_name="allocations"
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant", on_delete=models.PROTECT, related_name="allocations"
    )
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("order", "warehouse", "variant"), name="order_allocation_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="order_allocation_quantity_positive"
            ),
        ]


class OrderStatusHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, choices=Order.Status.choices)
    # Empty for changes made by the system or by a guest customer at checkout.
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
