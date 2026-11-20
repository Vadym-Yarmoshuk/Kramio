from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from backend.apps.carts.models import Cart
from backend.apps.checkout import config
from backend.apps.checkout.models import Payment, ShippingMethod
from backend.apps.checkout.store_settings import (
    active_shipping_methods,
    checkout_settings,
    payment_methods,
)
from backend.apps.events.services import record_event
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.orders.services import (
    OrderRuleError,
    physical_requirements,
    record_status_change,
    reserve_stock,
)

CENT = Decimal("0.01")


class CheckoutError(Exception):
    def __init__(self, message, *, field=None, status=400):
        super().__init__(message)
        self.message = message
        self.field = field
        self.status = status

    def as_dict(self):
        return {self.field or "detail": self.message}


# --- Money --------------------------------------------------------------------------


def vat_included(gross, rate):
    """VAT contained in a gross amount at `rate` percent, rounded to the cent."""
    return (gross * rate / (Decimal("100") + rate)).quantize(CENT, rounding=ROUND_HALF_UP)


def shipping_cost(method, items_total):
    if method.free_from is not None and items_total >= method.free_from:
        return Decimal("0.00")
    return method.price


def shipping_method(store, code):
    return ShippingMethod.objects.filter(store=store, code=code, is_active=True).first()


# --- Guest order access -------------------------------------------------------------


def order_access_token(order):
    """Secret that lets the guest who placed an order view it. Derived, never stored."""
    return salted_hmac("checkout.order_access", str(order.id), algorithm="sha256").hexdigest()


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


def quote(store, cart):
    lines = cart_lines(cart, strict=False) if cart else []
    items_total = sum((line.unit_price * line.quantity for line in lines), start=Decimal("0"))
    requires_shipping = any(line.product.product_type == "physical" for line in lines)
    settings_row = checkout_settings(store)
    methods = active_shipping_methods(store)
    payments = payment_methods(settings_row)
    return {
        "currency": store.default_currency,
        # Checkout needs a payment method, and a delivery method for physical goods.
        "checkout_available": bool(payments) and (bool(methods) or not requires_shipping),
        "items_total": str(items_total.quantize(CENT)),
        "requires_shipping": requires_shipping,
        "shipping_countries": list(settings_row.shipping_countries),
        "shipping_methods": [
            {
                "code": method.code,
                "name": method.name,
                "price": str(method.price),
                "free_from": str(method.free_from) if method.free_from is not None else None,
                "cost": str(shipping_cost(method, items_total)),
            }
            for method in methods
        ],
        "payment_methods": [{"code": code, "name": name} for code, name in payments],
        "vat_rate_percent": str(settings_row.vat_rate_percent),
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
    items_total = sum((line.unit_price * line.quantity for line in lines), start=Decimal("0"))

    requires_shipping = any(line.product.product_type == "physical" for line in lines)
    shipping_address = data.get("shipping_address")
    if requires_shipping:
        method = shipping_method(store, data.get("shipping_method", ""))
        if method is None:
            raise CheckoutError("Choose a shipping method.", field="shipping_method")
        if not shipping_address:
            raise CheckoutError("A shipping address is required.", field="shipping_address")
        if shipping_address["country_code"] not in settings_row.shipping_countries:
            raise CheckoutError("We do not ship to this country yet.", field="shipping_address")
        shipping_total = shipping_cost(method, items_total)
    else:
        method, shipping_total, shipping_address = None, Decimal("0.00"), None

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
        shipping_total=shipping_total,
        tax_rate_percent=settings_row.vat_rate_percent,
        tax_total=vat_included(items_total + shipping_total, settings_row.vat_rate_percent),
        invoice_requested=bool(data.get("invoice_requested")),
        buyer_tax_id=data.get("buyer_tax_id", "") if data.get("invoice_requested") else "",
        terms_version=settings_row.terms_version,
        terms_accepted_at=now,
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

    Payment.objects.create(
        organization_id=store.organization_id,
        order=order,
        provider=data["payment_method"],
        amount=items_total + shipping_total,
        currency=order.currency,
    )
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
            "shipping_total": str(shipping_total),
            "tax_total": str(order.tax_total),
            "currency": order.currency,
        },
    )
    return order, True


# --- Payments -----------------------------------------------------------------------


def pending_payment(order):
    return (
        Payment.objects.select_for_update()
        .filter(order=order, status=Payment.Status.PENDING)
        .first()
    )


def payment_instructions(order):
    payment = order.payments.order_by("-created_at").first()
    if payment is None or payment.status != Payment.Status.PENDING:
        return None
    if payment.provider == config.BANK_TRANSFER:
        settings_row = checkout_settings(order.store)
        return {
            "type": "bank_transfer",
            "recipient": settings_row.bank_recipient,
            "account": settings_row.bank_account,
            "title": f"Order {order.number}",
            "amount": str(payment.amount),
            "currency": payment.currency,
            "due_date": (order.created_at + timedelta(days=settings_row.bank_transfer_due_days))
            .date()
            .isoformat(),
        }
    return {"type": "online", "provider": payment.provider, "amount": str(payment.amount)}


def mark_paid(order, *, actor=None, reference=""):
    """Record a successful payment. The caller holds a row lock on `order`.
    Idempotent for an already paid order."""
    if order.payment_status == Order.PaymentStatus.PAID:
        return False
    payment = pending_payment(order)
    if payment is None or order.status == Order.Status.CANCELLED:
        raise OrderRuleError("This order has no pending payment.")
    payment.status = Payment.Status.PAID
    payment.paid_at = timezone.now()
    payment.marked_paid_by = actor
    payment.provider_reference = reference[:255]
    payment.save(
        update_fields=("status", "paid_at", "marked_paid_by", "provider_reference", "updated_at")
    )
    order.payment_status = Order.PaymentStatus.PAID
    order.save(update_fields=("payment_status", "updated_at"))
    record_event(
        event_type="order.paid",
        aggregate_type="order",
        aggregate_id=order.id,
        organization_id=order.organization_id,
        store_id=order.store_id,
        payload={
            "payment_id": str(payment.id),
            "provider": payment.provider,
            "amount": str(payment.amount),
            "currency": payment.currency,
        },
    )
    return True


def mark_failed(order, *, reason=""):
    payment = pending_payment(order)
    if payment is None:
        raise OrderRuleError("This order has no pending payment.")
    payment.status = Payment.Status.FAILED
    payment.provider_reference = reason[:255]
    payment.save(update_fields=("status", "provider_reference", "updated_at"))
    order.payment_status = Order.PaymentStatus.FAILED
    order.save(update_fields=("payment_status", "updated_at"))
    record_event(
        event_type="payment.failed",
        aggregate_type="order",
        aggregate_id=order.id,
        organization_id=order.organization_id,
        store_id=order.store_id,
        payload={"payment_id": str(payment.id), "provider": payment.provider},
    )
