import uuid

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.buyers.oidc import current_buyer
from backend.apps.buyers.services import AddressError, save_address
from backend.apps.carts.api import _cookie_name, _json_body, _store_or_404, checkout_cart
from backend.apps.carts.models import Cart
from backend.apps.checkout import config
from backend.apps.checkout.schemas import (
    CheckoutOptionsSerializer,
    CheckoutResultSerializer,
    PublicOrderSerializer,
)
from backend.apps.checkout.serializers import (
    CheckoutSerializer,
    DiscountCodeRequestSerializer,
    PaymentRetrySerializer,
    PaymentSimulationSerializer,
)
from backend.apps.checkout.services import (
    CheckoutError,
    apply_discount_to_cart,
    check_order_access,
    order_access_token,
    place_order,
    quote,
    shipping_method,
)
from backend.apps.checkout.store_settings import checkout_settings, payment_methods
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.orders.serializers import OrderSerializer, invoice_summary, order_invoice
from backend.apps.orders.services import OrderRuleError
from backend.apps.payments.models import Payment, PaymentEvent
from backend.apps.payments.providers import ProviderEvent
from backend.apps.payments.providers.fake import event_body
from backend.apps.payments.services import (
    mark_paid,
    payment_instructions,
    process_provider_event,
    retry_payment,
)
from backend.apps.security.ratelimit import rate_limit
from backend.apps.security.storefront import storefront_api
from backend.apps.shipping.services import (
    ShipmentError,
    needs_pickup_point,
    resolve_pickup_point,
    shipment_summary,
)
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import TenantMember, allows


def _cart_from_cookie(request, store):
    """The cart to check out: the signed-in buyer's or the guest's (any status, so a
    replayed checkout finds the cart it converted)."""
    return checkout_cart(request, store)


def public_order_data(order):
    items = list(order.items.all())
    return {
        "id": str(order.id),
        "number": order.number,
        "status": order.status,
        "payment_status": order.payment_status,
        "currency": order.currency,
        "email": order.customer.email,
        "items": [
            {
                "product_name": item.product_name,
                "sku": item.sku,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "line_total": str(item.unit_price * item.quantity),
            }
            for item in items
        ],
        "items_total": str(order.items_total),
        "discount_code": order.discount_code,
        "discount_total": str(order.discount_total),
        "shipping_method": (
            {"code": order.shipping_method, "name": order.shipping_method_name}
            if order.shipping_method
            else None
        ),
        "shipping_total": str(order.shipping_total),
        "tax_total": str(order.tax_total),
        "tax_breakdown": order.tax_breakdown,
        "vat_rate_percent": str(order.tax_rate_percent.normalize()),
        "total": str(order.grand_total),
        "shipping_address": order.shipping_address,
        "pickup_point": order.pickup_point or None,
        "shipments": [
            shipment_summary(shipment)
            for shipment in order.shipments.all()
            if shipment.status not in ("pending", "failed")
        ],
        "invoice_requested": order.invoice_requested,
        "invoice": invoice_summary(invoice) if (invoice := order_invoice(order)) else None,
        "created_at": order.created_at.isoformat(),
        "payment": payment_instructions(order),
        "can_simulate_payment": (
            settings.CHECKOUT_FAKE_PAYMENTS
            and order.payment_status == Order.PaymentStatus.PENDING
            and order.payments.filter(provider=config.FAKE_ONLINE, status="pending").exists()
        ),
    }


def _load_order(order_id):
    return (
        Order.objects.select_related("customer").prefetch_related("items").filter(pk=order_id).get()
    )


@extend_schema(
    responses={200: CheckoutOptionsSerializer, **errors(404)},
    summary="Shipping and payment options and totals for the current cart",
    tags=["storefront"],
)
@storefront_api(["GET"])
def checkout_options(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    cart = _cart_from_cookie(request, store)
    if cart is not None and cart.status != Cart.Status.ACTIVE:
        cart = None
    return JsonResponse(quote(store, cart))


# A stranger could try many codes: limited like other sensitive storefront actions.
@rate_limit("sensitive")
@extend_schema(
    request=DiscountCodeRequestSerializer,
    responses={200: CheckoutOptionsSerializer, **errors(400, 403, 404, 409, 429)},
    summary="Check a discount code against the cart",
    description="Returns the checkout options with the discount applied. Send the code again "
    "with the order; it is checked again then, with the buyer's email.",
    tags=["storefront"],
)
@storefront_api(["POST"])
def checkout_discount(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    serializer = DiscountCodeRequestSerializer(data=_json_body(request) or {})
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    cart = _cart_from_cookie(request, store)
    if cart is not None and cart.status != Cart.Status.ACTIVE:
        cart = None
    try:
        discount = apply_discount_to_cart(store, cart, serializer.validated_data["code"])
    except CheckoutError as exc:
        return JsonResponse(exc.as_dict(), status=exc.status)
    return JsonResponse(quote(store, cart, discount))


@rate_limit("checkout")
@extend_schema(
    request=CheckoutSerializer,
    parameters=[
        OpenApiParameter(
            "Idempotency-Key",
            str,
            OpenApiParameter.HEADER,
            required=True,
            description="UUID; repeating it returns the same order (200) instead of a new one",
        )
    ],
    responses={
        201: CheckoutResultSerializer,
        200: CheckoutResultSerializer,
        **errors(400, 403, 404, 409, 429),
    },
    summary="Place a guest order from the cart",
    tags=["storefront"],
)
@storefront_api(["POST"])
def checkout(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    try:
        idempotency_key = str(uuid.UUID(request.headers.get("Idempotency-Key", "")))
    except ValueError:
        return JsonResponse({"detail": "Send a UUID in the Idempotency-Key header."}, status=400)
    data = _json_body(request)
    if data is None:
        return JsonResponse({"detail": "Expected a JSON object."}, status=400)
    serializer = CheckoutSerializer(data=data)
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    cart = _cart_from_cookie(request, store)
    if cart is None:
        return JsonResponse({"detail": "Your cart is empty."}, status=409)
    data = dict(serializer.validated_data)
    method = shipping_method(store, data.get("shipping_method", ""))
    if method is not None and needs_pickup_point(method):
        # A network call to the carrier: here, before any lock is taken.
        try:
            data["pickup_point"] = resolve_pickup_point(
                store, method, data.get("pickup_point_id", "")
            )
        except ShipmentError as exc:
            return JsonResponse({"pickup_point_id": [str(exc)]}, status=400)

    data["buyer_account"] = current_buyer(request)
    try:
        order, created = place_order(
            store=store,
            cart=cart,
            data=data,
            idempotency_key=idempotency_key,
        )
    except CheckoutError as exc:
        return JsonResponse(exc.as_dict(), status=exc.status)

    address = order.shipping_address or order.billing_address
    if created and data["buyer_account"] and data.get("save_address") and address:
        try:
            save_address(data["buyer_account"], store.organization_id, address)
        except AddressError:
            pass  # the limit is reached: the order matters, the saved address does not

    order = _load_order(order.pk)
    response = JsonResponse(
        {"order": public_order_data(order), "access_token": order_access_token(order)},
        status=201 if created else 200,
    )
    # The converted cart is finished; the browser starts a new one on the next visit.
    response.delete_cookie(_cookie_name(store.id), path=f"/api/v1/storefront/stores/{store.id}/")
    return response


def _guest_order(request, store_id, order_id):
    order = (
        Order.objects.filter(
            pk=order_id,
            store_id=store_id,
            source=Order.Source.CHECKOUT,
        )
        .select_related("customer")
        .first()
    )
    if order is None or not check_order_access(order, request.headers.get("X-Order-Token", "")):
        return None
    return order


@extend_schema(
    parameters=[OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)],
    responses={200: PublicOrderSerializer, **errors(404)},
    summary="Guest order status",
    tags=["storefront"],
)
@storefront_api(["GET"])
def guest_order_detail(request, store_id, order_id):
    order = _guest_order(request, store_id, order_id)
    if order is None:
        return JsonResponse({"detail": "Order not found."}, status=404)
    return JsonResponse(public_order_data(_load_order(order.pk)))


@rate_limit("sensitive")
@extend_schema(
    request=PaymentSimulationSerializer,
    parameters=[OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)],
    responses={200: PublicOrderSerializer, **errors(400, 403, 404, 409, 429)},
    summary="Simulate an online payment (development only, CHECKOUT_FAKE_PAYMENTS)",
    tags=["storefront"],
)
@storefront_api(["POST"])
def simulate_payment(request, store_id, order_id):
    """Development stand-in for a payment provider's return URL and webhook."""
    if not settings.CHECKOUT_FAKE_PAYMENTS:
        return JsonResponse({"detail": "Not found."}, status=404)
    order = _guest_order(request, store_id, order_id)
    if order is None:
        return JsonResponse({"detail": "Order not found."}, status=404)
    serializer = PaymentSimulationSerializer(data=_json_body(request) or {})
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    payment = order.payments.filter(
        provider=config.FAKE_ONLINE, status=Payment.Status.PENDING
    ).first()
    if payment is None:
        return JsonResponse({"detail": "This order has no simulated payment."}, status=409)
    # The same path as a real provider webhook: deduplication, amount check, settlement.
    body = event_body(payment, serializer.validated_data["result"])
    outcome = process_provider_event(
        config.FAKE_ONLINE,
        ProviderEvent(
            event_id=body["id"],
            event_type=body["type"],
            payment_id=body["payment_id"],
            amount=payment.amount,
            currency=payment.currency,
            payload=body,
        ),
    )
    if outcome != PaymentEvent.Outcome.APPLIED:
        return JsonResponse({"detail": "The payment could not be updated."}, status=409)
    return JsonResponse(public_order_data(_load_order(order.pk)))


@rate_limit("sensitive")
@extend_schema(
    request=PaymentRetrySerializer,
    parameters=[OpenApiParameter("X-Order-Token", str, OpenApiParameter.HEADER, required=True)],
    responses={200: PublicOrderSerializer, **errors(400, 403, 404, 409, 429)},
    summary="Pay again after a failed payment",
    description="Starts a new payment; for hosted providers the order's payment has a "
    "redirect_url to send the buyer to.",
    tags=["storefront"],
)
@storefront_api(["POST"])
def retry_order_payment(request, store_id, order_id):
    order = _guest_order(request, store_id, order_id)
    if order is None:
        return JsonResponse({"detail": "Order not found."}, status=404)
    serializer = PaymentRetrySerializer(data=_json_body(request) or {})
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    method = serializer.validated_data["payment_method"]
    if method not in {code for code, _ in payment_methods(checkout_settings(order.store))}:
        return JsonResponse({"payment_method": "Choose an available payment method."}, status=400)
    try:
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            retry_payment(locked, method)
    except OrderRuleError as exc:
        return JsonResponse({"detail": str(exc)}, status=409)
    return JsonResponse(public_order_data(_load_order(order.pk)))


@extend_schema(
    request=inline_serializer(
        name="MarkPaid", fields={"reference": serializers.CharField(required=False)}
    ),
    responses={200: OrderSerializer, **errors(403, 404, 409)},
    summary="Record a received bank transfer",
)
@api_view(["POST"])
@permission_classes([TenantMember, allows(Capability.RECORD_PAYMENTS)])
def mark_order_paid(request, order_id):
    """Merchant confirms a bank transfer arrived."""
    tenant = current_tenant(request)
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .filter(pk=order_id, organization=tenant.organization)
            .first()
        )
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            mark_paid(order, actor=request.user, reference=str(request.data.get("reference", "")))
        except OrderRuleError as exc:
            transaction.set_rollback(True)
            return Response({"detail": str(exc)}, status=409)
    order = (
        Order.objects.filter(pk=order.pk)
        .select_related("store", "customer", "warehouse")
        .prefetch_related("items", "status_history__changed_by")
        .get()
    )
    return Response(OrderSerializer(order).data)
