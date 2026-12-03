from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from backend.apps.carts.models import Cart
from backend.apps.checkout.models import ShippingMethod
from backend.apps.checkout.store_settings import (
    active_shipping_methods,
    checkout_settings,
    payment_methods,
)
from backend.apps.checkout.tax import tax_breakdown, total_vat
from backend.apps.discounts.services import AppliedDiscount, DiscountError, apply_code
from backend.apps.events.services import record_event
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.orders.services import (
    OrderRuleError,
    physical_requirements,
    record_status_change,
    reserve_stock,
)
from backend.apps.payments.services import start_payment
from backend.apps.shipping.services import method_available, needs_pickup_point

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


class CheckoutError(Exception):
    def __init__(self, message, *, field=None, status=400):
        super().__init__(message)
        self.message = message
        self.field = field
        self.status = status

    def as_dict(self):
        return {self.field or "detail": self.message}


# --- Money --------------------------------------------------------------------------


def shipping_cost(method, items_total, discount=None):
    """Cost of a method for items worth `items_total` after the discount."""
    if discount is not None and discount.free_shipping:
        return ZERO
    if method.free_from is not None and items_total >= method.free_from:
        return ZERO
    return method.price


def shipping_method(store, code):
    method = ShippingMethod.objects.filter(store=store, code=code, is_active=True).first()
    return method if method is not None and method_available(method, store) else None


# --- Guest order access -------------------------------------------------------------


def order_access_token(order):
    """Secret that lets the guest who placed an order view it. Derived, never stored."""
    return salted_hmac("checkout.order_access", str(order.id), algorithm="sha256").hexdigest()


def order_page_url(order):
    """The buyer's order status page. The access token is in the URL fragment, which
    browsers never send to servers."""
    from backend.apps.domains.services import store_base_url

    return f"{store_base_url(order.store_id)}order/{order.id}#token={order_access_token(order)}"


def check_order_access(order, token):
    return bool(token) and constant_time_compare(order_access_token(order), token)


# --- Cart ---------------------------------------------------------------------------


@dataclass
class Line:
    variant: object
    product: object
    quantity: int
    unit_price: Decimal


def cart_lines(cart, *, strict):
    """Current lines with server prices. `strict` raises when a line cannot be bought."""
    from backend.apps.catalog.models import Price, Product, ProductVariant

    items = cart.items.select_related("variant__product").prefetch_related(
        Prefetch(
            "variant__prices",
            queryset=Price.objects.filter(
                currency=cart.store.default_currency, organization_id=cart.organization_id
            ),
            to_attr="checkout_prices",
        )
    )
    lines = []
    for item in items.order_by("created_at"):
        variant, product = item.variant, item.variant.product
        price = variant.checkout_prices[0] if variant.checkout_prices else None
        sellable = (
            variant.status == ProductVariant.Status.ACTIVE
            and product.status == Product.Status.ACTIVE
            and product.store_id == cart.store_id
            and price is not None
        )
        if not sellable:
            if strict:
                raise CheckoutError(
                    f"{product.name} is no longer available. Remove it from the cart.", status=409
                )
            continue
        lines.append(Line(variant, product, item.quantity, price.amount))
    return lines


def lines_total(lines):
    return sum((line.unit_price * line.quantity for line in lines), start=Decimal("0"))


def apply_discount_to_cart(store, cart, code) -> AppliedDiscount:
    """Check a code against the current cart (before the buyer gives an email)."""
    lines = cart_lines(cart, strict=False) if cart else []
    if not lines:
        raise CheckoutError("Your cart is empty.", status=409)
    try:
        return apply_code(store, code, lines_total(lines))
    except DiscountError as exc:
        raise CheckoutError(str(exc), field="discount_code") from None


def product_rate(product, settings_row):
    """The product's VAT rate, or the store's when the product has none."""
    rate = product.vat_rate_percent
    return settings_row.vat_rate_percent if rate is None else rate


def line_rate(line, settings_row):
    return product_rate(line.product, settings_row)


def quote(store, cart, discount: AppliedDiscount | None = None):
    lines = cart_lines(cart, strict=False) if cart else []
    items_total = lines_total(lines)
    discount_total = discount.amount if discount else ZERO
    requires_shipping = any(line.product.product_type == "physical" for line in lines)
    has_digital_items = any(line.product.product_type == "digital" for line in lines)
    settings_row = checkout_settings(store)
    methods = active_shipping_methods(store)
    payments = payment_methods(settings_row)
    return {
        "currency": store.default_currency,
        # Checkout needs a payment method, and a delivery method for physical goods.
        "checkout_available": bool(payments) and (bool(methods) or not requires_shipping),
        "items_total": str(items_total.quantize(CENT)),
        "discount": discount.as_dict() if discount else None,
        "discount_total": str(discount_total),
        "requires_shipping": requires_shipping,
        "has_digital_items": has_digital_items,
        "shipping_countries": list(settings_row.shipping_countries),
        "shipping_methods": [
            {
                "code": method.code,
                "name": method.name,
                "price": str(method.price),
                "free_from": str(method.free_from) if method.free_from is not None else None,
                "cost": str(shipping_cost(method, items_total - discount_total, discount)),
                "pickup_point": needs_pickup_point(method),
            }
            for method in methods
        ],
        "payment_methods": [{"code": code, "name": name} for code, name in payments],
        "vat_rate_percent": str(settings_row.vat_rate_percent),
        "vat_rates": sorted(
            {str(line_rate(line, settings_row).quantize(CENT)) for line in lines},
            key=Decimal,
            reverse=True,
        ),
        "terms_version": settings_row.terms_version,
        "terms_url": settings_row.terms_url,
        "withdrawal_days": settings_row.withdrawal_days,
    }


# --- Placing an order ---------------------------------------------------------------

ADDRESS_FIELDS = (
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
)


def _address_snapshot(address):
    return {field: address.get(field, "") for field in ADDRESS_FIELDS} if address else {}


def place_order(*, store, cart, data, idempotency_key):
    """Turn the guest cart into a confirmed, stock-reserved order awaiting payment.

    Idempotent: repeating the request with the same key returns the first order.
    Returns (order, created).
    """
    settings_row = checkout_settings(store)
    payment_codes = {code for code, _ in payment_methods(settings_row)}
    if data["payment_method"] not in payment_codes:
        raise CheckoutError("Choose an available payment method.", field="payment_method")

    try:
        with transaction.atomic():
            return _place_order_locked(store, cart, data, idempotency_key, settings_row)
    except IntegrityError:
        # A parallel request with the same key won the race.
        existing = Order.objects.filter(
            store=store, checkout_idempotency_key=idempotency_key, cart_id=cart.pk
        ).first()
        if existing is None:
            raise
        return existing, False


def _place_order_locked(store, cart, data, idempotency_key, settings_row):
    locked_cart = (
        Cart.objects.select_for_update().select_related("store").filter(pk=cart.pk).first()
    )
    existing = Order.objects.filter(store=store, checkout_idempotency_key=idempotency_key).first()
    if existing:
        # A replay is valid only from the same cart, so a leaked key reveals nothing.
        if existing.cart_id != cart.pk:
            raise CheckoutError("This checkout request was already used.", status=409)
        return existing, False
    if (
        locked_cart is None
        or locked_cart.status != Cart.Status.ACTIVE
        or locked_cart.expires_at <= timezone.now()
    ):
        raise CheckoutError("Your cart is no longer active.", status=409)

    lines = cart_lines(locked_cart, strict=True)
    if not lines:
        raise CheckoutError("Your cart is empty.", status=409)
    # Unpaid orders reserve stock; a cap keeps one order from holding all of it.
    if sum(line.quantity for line in lines) > settings.CHECKOUT_MAX_UNITS_PER_ORDER:
        raise CheckoutError(
            f"One order can contain at most {settings.CHECKOUT_MAX_UNITS_PER_ORDER} items. "
            "Contact the store for larger orders.",
            field="items",
        )
    items_total = lines_total(lines)
    discount = None
    if data.get("discount_code"):
        try:
            # Locked until the order is saved: parallel orders cannot pass the limits.
            discount = apply_code(
                store, data["discount_code"], items_total, email=data["email"], lock=True
            )
        except DiscountError as exc:
            raise CheckoutError(str(exc), field="discount_code") from None
    discount_total = discount.amount if discount else ZERO

    requires_shipping = any(line.product.product_type == "physical" for line in lines)
    has_digital_items = any(line.product.product_type == "digital" for line in lines)
    if has_digital_items and not data.get("accept_digital_delivery"):
        raise CheckoutError(
            "Confirm that you want the digital products delivered at once and lose the "
            "right of withdrawal for them.",
            field="accept_digital_delivery",
        )
    shipping_address = data.get("shipping_address")
    if requires_shipping:
        method = shipping_method(store, data.get("shipping_method", ""))
        if method is None:
            raise CheckoutError("Choose a shipping method.", field="shipping_method")
        if not shipping_address:
            raise CheckoutError("A shipping address is required.", field="shipping_address")
        if shipping_address["country_code"] not in settings_row.shipping_countries:
            raise CheckoutError("We do not ship to this country yet.", field="shipping_address")
        pickup_point = data.get("pickup_point") or {}
        if needs_pickup_point(method):
            # Resolved at the carrier by the view, before this transaction.
            if pickup_point.get("carrier") != method.carrier:
                raise CheckoutError("Choose a pickup point.", field="pickup_point_id")
            if not (data.get("phone") or shipping_address.get("phone")):
                raise CheckoutError(
                    "A phone number is required for delivery to a pickup point.", field="phone"
                )
        else:
            pickup_point = {}
        shipping_total = shipping_cost(method, items_total - discount_total, discount)
    else:
        method, shipping_total, shipping_address, pickup_point = None, ZERO, None, {}

    billing_address = data.get("billing_address") or shipping_address
    if data.get("invoice_requested") and not billing_address:
        raise CheckoutError(
            "A billing address is required for an invoice.", field="billing_address"
        )

    customer, _ = Customer.objects.get_or_create(
        organization_id=store.organization_id,
        email=data["email"],
        defaults={
            "first_name": data["first_name"],
            "last_name": data["last_name"],
            "phone": data.get("phone", ""),
        },
    )
    breakdown = tax_breakdown(
        ((line_rate(line, settings_row), line.unit_price * line.quantity) for line in lines),
        discount=discount_total,
        shipping=shipping_total,
        shipping_rate=settings_row.vat_rate_percent,
    )
    now = timezone.now()
    order = Order.objects.create(
        organization_id=store.organization_id,
        store=store,
        customer=customer,
        status=Order.Status.CONFIRMED,
        source=Order.Source.CHECKOUT,
        payment_status=Order.PaymentStatus.PENDING,
        currency=store.default_currency,
        shipping_address=_address_snapshot(shipping_address),
        billing_address=_address_snapshot(billing_address),
        shipping_method=method.code if method else "",
        shipping_method_name=method.name if method else "",
        shipping_carrier=method.carrier if method else "",
        shipping_service=method.service if method else "",
        pickup_point=pickup_point,
        buyer_account=data.get("buyer_account"),
        shipping_total=shipping_total,
        discount=discount.discount if discount else None,
        discount_code=discount.code if discount else "",
        discount_total=discount_total,
        tax_rate_percent=settings_row.vat_rate_percent,
        tax_breakdown=breakdown,
        tax_total=total_vat(breakdown),
        invoice_requested=bool(data.get("invoice_requested")),
        buyer_tax_id=data.get("buyer_tax_id", "") if data.get("invoice_requested") else "",
        terms_version=settings_row.terms_version,
        terms_accepted_at=now,
        digital_delivery_consent_at=now if has_digital_items else None,
        checkout_idempotency_key=idempotency_key,
        cart=locked_cart,
    )
    order_items = OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            variant=line.variant,
            product_name=line.product.name,
            sku=line.variant.sku,
            product_type=line.product.product_type,
            quantity=line.quantity,
            unit_price=line.unit_price,
            tax_rate_percent=line_rate(line, settings_row),
        )
        for line in lines
    )
    try:
        reserve_stock(order, physical_requirements(order_items))
    except OrderRuleError:
        raise CheckoutError(
            "Some items are no longer in stock. Update your cart and try again.", status=409
        ) from None
    order.save(update_fields=("warehouse", "updated_at"))

    start_payment(order, data["payment_method"])
    locked_cart.status = Cart.Status.CONVERTED
    locked_cart.save(update_fields=("status", "updated_at"))

    record_status_change(order, "", Order.Status.CONFIRMED, None)
    record_event(
        event_type="order.placed",
        aggregate_type="order",
        aggregate_id=order.id,
        organization_id=order.organization_id,
        store_id=order.store_id,
        payload={
            "customer_id": str(customer.id),
            "payment_method": data["payment_method"],
            "shipping_method": order.shipping_method,
            "items_total": str(items_total),
            "discount_code": order.discount_code,
            "discount_total": str(discount_total),
            "shipping_total": str(shipping_total),
            "tax_total": str(order.tax_total),
            "currency": order.currency,
        },
    )
    return order, True
