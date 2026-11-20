import hashlib
import uuid

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.carts.api import _cookie_name, _json_body, _store_or_404
from backend.apps.carts.models import Cart
from backend.apps.catalog.api import membership_required
from backend.apps.checkout import config
from backend.apps.checkout.serializers import CheckoutSerializer, PaymentSimulationSerializer
from backend.apps.checkout.services import (
    CheckoutError,
    check_order_access,
    mark_failed,
    mark_paid,
    order_access_token,
    payment_instructions,
    place_order,
    quote,
)
from backend.apps.orders.models import Order
from backend.apps.orders.serializers import OrderSerializer
from backend.apps.orders.services import OrderRuleError
from backend.apps.organizations.models import Membership

PAYMENT_ROLES = (
    Membership.Role.OWNER,
    Membership.Role.ADMIN,
    Membership.Role.MANAGER,
    Membership.Role.ACCOUNTANT,
)


def _cart_from_cookie(request, store):
    """The guest's cart in any status (a converted cart is needed for safe replays)."""
    raw_token = request.COOKIES.get(_cookie_name(store.id))
    if not raw_token:
        return None
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return Cart.objects.filter(store=store, guest_token_hash=token_hash).first()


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
        "shipping_method": (
            {"code": order.shipping_method, "name": order.shipping_method_name}
            if order.shipping_method
            else None
        ),
        "shipping_total": str(order.shipping_total),
        "tax_total": str(order.tax_total),
        "vat_rate_percent": str(order.tax_rate_percent.normalize()),
        "total": str(order.grand_total),
        "shipping_address": order.shipping_address,
        "invoice_requested": order.invoice_requested,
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


@require_GET
def checkout_options(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    cart = _cart_from_cookie(request, store)
    if cart is not None and cart.status != Cart.Status.ACTIVE:
        cart = None
    return JsonResponse(quote(store, cart))


@require_POST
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

    try:
        order, created = place_order(
            store=store,
            cart=cart,
            data=serializer.validated_data,
            idempotency_key=idempotency_key,
        )
    except CheckoutError as exc:
        return JsonResponse(exc.as_dict(), status=exc.status)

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


@require_GET
def guest_order_detail(request, store_id, order_id):
    order = _guest_order(request, store_id, order_id)
    if order is None:
        return JsonResponse({"detail": "Order not found."}, status=404)
    return JsonResponse(public_order_data(_load_order(order.pk)))


@require_POST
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
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if not order.payments.filter(provider=config.FAKE_ONLINE, status="pending").exists():
            return JsonResponse({"detail": "This order has no simulated payment."}, status=409)
        try:
            if serializer.validated_data["result"] == "succeeded":
                mark_paid(order, reference="simulated")
            else:
                mark_failed(order, reason="simulated failure")
        except OrderRuleError as exc:
            transaction.set_rollback(True)
            return JsonResponse({"detail": str(exc)}, status=409)
    return JsonResponse(public_order_data(_load_order(order.pk)))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_order_paid(request, order_id):
    """Merchant confirms a bank transfer arrived."""
    membership, error = membership_required(request)
    if error:
        return error
    if membership.role not in PAYMENT_ROLES:
        return Response({"detail": "Not allowed."}, status=status.HTTP_403_FORBIDDEN)
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .filter(pk=order_id, organization=membership.organization)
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
