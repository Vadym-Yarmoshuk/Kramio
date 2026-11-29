import hashlib
import json
import secrets
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Prefetch
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema

from backend.apps.buyers.oidc import current_buyer
from backend.apps.carts.models import Cart, CartItem
from backend.apps.carts.schemas import (
    CartItemAddSerializer,
    CartItemUpdateSerializer,
    CartSerializer,
)
from backend.apps.carts.storefront_api import storefront_image_url
from backend.apps.catalog.availability import is_available, variants_in_stock
from backend.apps.catalog.models import Price, Product, ProductImage, ProductVariant
from backend.apps.openapi import errors
from backend.apps.security.ratelimit import rate_limit
from backend.apps.security.storefront import storefront_api
from backend.apps.stores.models import Store

TOKEN_COOKIE_AGE = 60 * 60 * 24 * 30


def _cookie_name(store_id):
    return f"commerce_cart_{store_id.hex}"


def cookie_cart(request, store):
    """The cart of this browser's cookie, in any status (or None)."""
    raw_token = request.COOKIES.get(_cookie_name(store.id))
    if not raw_token:
        return None
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return Cart.objects.filter(store=store, guest_token_hash=token_hash).first()


def _alive(cart):
    """Active and not expired; an active cart past its time is marked expired."""
    if cart.status == Cart.Status.ACTIVE and cart.expires_at > timezone.now():
        return True
    if cart.status == Cart.Status.ACTIVE:
        cart.status = Cart.Status.EXPIRED
        cart.save(update_fields=("status", "updated_at"))
    return False


def _merge(source, target):
    """Move the guest cart's lines into the account's cart; the guest cart ends."""
    with transaction.atomic():
        source = Cart.objects.select_for_update().get(pk=source.pk)
        if source.status != Cart.Status.ACTIVE:
            return  # merged by a parallel request
        for item in source.items.all():
            line, created = CartItem.objects.get_or_create(
                cart=target, variant=item.variant, defaults={"quantity": item.quantity}
            )
            if not created:
                line.quantity = min(9999, line.quantity + item.quantity)
                line.save(update_fields=("quantity", "updated_at"))
        source.status = Cart.Status.EXPIRED
        source.save(update_fields=("status", "updated_at"))
        _refresh(target)


def _cart_for_request(request, store, create=False):
    """The cart to use: the signed-in buyer's (a guest cart from this browser joins it) or
    the guest's own. A guest never gets a cart that belongs to an account."""
    buyer = current_buyer(request)
    guest = cookie_cart(request, store)
    if guest is not None and not _alive(guest):
        guest = None
    if buyer is None:
        if guest is not None and guest.buyer_account_id is None:
            return guest, None
    else:
        if guest is not None and guest.buyer_account_id not in (None, buyer.id):
            guest = None
        account_cart = (
            Cart.objects.filter(
                store=store,
                buyer_account=buyer,
                status=Cart.Status.ACTIVE,
                expires_at__gt=timezone.now(),
            )
            .order_by("-updated_at")
            .first()
        )
        if account_cart is None and guest is not None:
            Cart.objects.filter(pk=guest.pk, buyer_account__isnull=True).update(buyer_account=buyer)
            guest.refresh_from_db()
            if guest.buyer_account_id == buyer.id:
                return guest, None
        elif account_cart is not None:
            if guest is not None and guest.pk != account_cart.pk:
                _merge(guest, account_cart)
            return account_cart, None
    if not create:
        return None, None

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    cart = Cart.objects.create(
        organization=store.organization,
        store=store,
        guest_token_hash=token_hash,
        buyer_account=buyer,
        expires_at=timezone.now() + timedelta(days=30),
    )
    return cart, raw_token


def checkout_cart(request, store):
    """The cart for checkout: the usable cart, or for a replayed checkout the cart this
    browser just converted (never another buyer's)."""
    cart, _ = _cart_for_request(request, store)
    if cart is not None:
        return cart
    cart = cookie_cart(request, store)
    buyer = current_buyer(request)
    if cart is not None and cart.buyer_account_id in (None, buyer.id if buyer else None):
        return cart
    return None


def _set_cart_cookie(response, store, token):
    if token:
        response.set_cookie(
            _cookie_name(store.id),
            token,
            max_age=TOKEN_COOKIE_AGE,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path=f"/api/v1/storefront/stores/{store.id}/",
        )
    return response


def _cart_payload(cart):
    lines = []
    subtotal = Decimal("0.00")
    has_unpriced_item = False
    items = list(
        cart.items.select_related("variant__product")
        .prefetch_related(
            Prefetch(
                "variant__prices",
                queryset=Price.objects.filter(
                    currency=cart.store.default_currency,
                    organization_id=cart.organization_id,
                ),
                to_attr="store_prices",
            ),
            Prefetch(
                "variant__product__images",
                queryset=ProductImage.objects.order_by("position", "created_at"),
                to_attr="cart_images",
            ),
        )
        .order_by("created_at")
    )
    in_stock_ids = variants_in_stock(cart.organization_id, (item.variant_id for item in items))
    for item in items:
        variant = item.variant
        product = variant.product
        # Price is unique per (variant, currency), so the list has at most one entry.
        price = variant.store_prices[0] if variant.store_prices else None
        unit_price = price.amount if price else None
        line_total = unit_price * item.quantity if unit_price is not None else None
        if line_total is None:
            has_unpriced_item = True
        else:
            subtotal += line_total
        lines.append(
            {
                "id": str(item.id),
                "variant_id": str(item.variant_id),
                "product_name": product.name,
                "sku": variant.sku,
                "quantity": item.quantity,
                "unit_price": str(unit_price) if unit_price is not None else None,
                "line_total": str(line_total) if line_total is not None else None,
                "currency": cart.store.default_currency,
                # False when the product was archived or sold out after it was added.
                "available": (
                    variant.status == ProductVariant.Status.ACTIVE
                    and product.status == Product.Status.ACTIVE
                    and is_available(product.product_type, variant.id, in_stock_ids)
                ),
                "image_url": (
                    storefront_image_url(cart.store_id, product.cart_images[0].id)
                    if product.status == Product.Status.ACTIVE and product.cart_images
                    else None
                ),
            }
        )
    return {
        "id": str(cart.id),
        "store_id": str(cart.store_id),
        "currency": cart.store.default_currency,
        "items": lines,
        "subtotal": None if has_unpriced_item else str(subtotal),
        "expires_at": cart.expires_at.isoformat(),
    }


def _json_body(request):
    try:
        value = json.loads(request.body or b"{}")
    except json.JSONDecodeError, UnicodeDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _store_or_404(store_id):
    return (
        Store.objects.select_related("organization")
        .filter(
            id=store_id,
            status=Store.Status.ACTIVE,
            organization__status="active",
        )
        .first()
    )


def _refresh(cart):
    cart.expires_at = timezone.now() + timedelta(days=30)
    cart.save(update_fields=("expires_at", "updated_at"))


@rate_limit("storefront_write")
@ensure_csrf_cookie
@extend_schema(
    methods=["GET"],
    responses={200: CartSerializer, **errors(404)},
    summary="The guest cart (created on first visit; sets the cart and CSRF cookies)",
    tags=["storefront"],
)
@extend_schema(
    methods=["DELETE"],
    responses={200: CartSerializer, **errors(403, 404, 429)},
    summary="Empty the guest cart",
    tags=["storefront"],
)
@storefront_api(["GET", "DELETE"])
def cart_detail(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    cart, new_token = _cart_for_request(request, store, create=request.method == "GET")
    if request.method == "DELETE":
        if cart:
            cart.items.all().delete()
            _refresh(cart)
        response = JsonResponse(_cart_payload(cart) if cart else {"items": []})
        return _set_cart_cookie(
            response, store, new_token or request.COOKIES.get(_cookie_name(store.id))
        )
    response = JsonResponse(_cart_payload(cart))
    return _set_cart_cookie(response, store, new_token)


@rate_limit("storefront_write")
@extend_schema(
    request=CartItemAddSerializer,
    responses={200: CartSerializer, 201: CartSerializer, **errors(400, 403, 404, 409, 429)},
    summary="Add a variant to the cart (quantities merge; sold-out items are rejected)",
    tags=["storefront"],
)
@storefront_api(["POST"])
def cart_items(request, store_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    data = _json_body(request)
    if data is None:
        return JsonResponse({"detail": "Expected a JSON object."}, status=400)
    variant_id = data.get("variant_id")
    quantity = data.get("quantity", 1)
    if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 9999:
        return JsonResponse({"quantity": "Enter a positive integer."}, status=400)
    try:
        variant_id = uuid.UUID(str(variant_id))
    except ValueError, TypeError, AttributeError:
        return JsonResponse({"variant_id": "Enter a valid variant ID."}, status=400)
    variant = (
        ProductVariant.objects.select_related("product")
        .filter(
            id=variant_id,
            organization=store.organization,
            status=ProductVariant.Status.ACTIVE,
            product__store=store,
            product__status=Product.Status.ACTIVE,
        )
        .first()
    )
    if variant is None:
        return JsonResponse({"detail": "Product variant not found."}, status=404)
    if not Price.objects.filter(
        variant=variant,
        organization=store.organization,
        currency=store.default_currency,
    ).exists():
        return JsonResponse(
            {"detail": "This product is not currently priced for the store currency."}, status=400
        )
    # The cart does not reserve stock; this only stops adding items that are sold out now.
    if not is_available(
        variant.product.product_type,
        variant.id,
        variants_in_stock(store.organization_id, [variant.id]),
    ):
        return JsonResponse({"detail": "This product is out of stock."}, status=409)

    cart, new_token = _cart_for_request(request, store, create=True)
    try:
        with transaction.atomic():
            item, created = CartItem.objects.get_or_create(
                cart=cart,
                variant=variant,
                defaults={"quantity": quantity},
            )
            if not created:
                # Atomic conditional UPDATE: concurrent additions cannot overwrite each other.
                updated = CartItem.objects.filter(pk=item.pk, quantity__lte=9999 - quantity).update(
                    quantity=F("quantity") + quantity, updated_at=timezone.now()
                )
                if not updated:
                    return JsonResponse(
                        {"quantity": "A cart line cannot exceed 9999 units."}, status=400
                    )
            _refresh(cart)
    except IntegrityError:
        return JsonResponse({"detail": "Unable to update cart."}, status=409)
    response = JsonResponse(_cart_payload(cart), status=201 if created else 200)
    return _set_cart_cookie(
        response, store, new_token or request.COOKIES.get(_cookie_name(store.id))
    )


@rate_limit("storefront_write")
@extend_schema(
    methods=["PATCH"],
    request=CartItemUpdateSerializer,
    responses={200: CartSerializer, **errors(400, 403, 404, 409, 429)},
    summary="Change a cart item's quantity",
    tags=["storefront"],
)
@extend_schema(
    methods=["DELETE"],
    responses={200: CartSerializer, **errors(403, 404, 429)},
    summary="Remove a cart item",
    tags=["storefront"],
)
@storefront_api(["PATCH", "DELETE"])
def cart_item_detail(request, store_id, item_id):
    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    cart, new_token = _cart_for_request(request, store)
    if cart is None:
        return JsonResponse({"detail": "Cart item not found."}, status=404)
    item = CartItem.objects.filter(id=item_id, cart=cart).first()
    if item is None:
        return JsonResponse({"detail": "Cart item not found."}, status=404)
    if request.method == "DELETE":
        item.delete()
    else:
        data = _json_body(request)
        quantity = data.get("quantity") if data else None
        if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= 9999:
            return JsonResponse({"quantity": "Enter a positive integer."}, status=400)
        item.quantity = quantity
        item.save(update_fields=("quantity", "updated_at"))
    _refresh(cart)
    return _set_cart_cookie(
        JsonResponse(_cart_payload(cart)),
        store,
        new_token or request.COOKIES.get(_cookie_name(store.id)),
    )
