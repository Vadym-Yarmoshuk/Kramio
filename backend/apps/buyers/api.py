"""Storefront endpoints for buyer accounts: state, sign-in, callback, sign-out, orders."""

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponseRedirect, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers

from backend.apps.buyers import oidc
from backend.apps.carts.api import _store_or_404
from backend.apps.openapi import errors
from backend.apps.orders.models import Order
from backend.apps.security.ratelimit import rate_limit
from backend.apps.security.storefront import storefront_api


class BuyerSerializer(serializers.Serializer):
    email = serializers.EmailField()
    email_verified = serializers.BooleanField()
    first_name = serializers.CharField(allow_blank=True)
    last_name = serializers.CharField(allow_blank=True)


class AccountStateSerializer(serializers.Serializer):
    enabled = serializers.BooleanField(help_text="Buyer accounts are switched on.")
    account = BuyerSerializer(allow_null=True, help_text="The signed-in buyer, or null.")


class AccountOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    created_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=Order.Status.choices)
    payment_status = serializers.ChoiceField(choices=Order.PaymentStatus.choices)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    items = serializers.IntegerField(help_text="Number of units.")
    access_token = serializers.CharField(help_text="For the order status page (#token=).")


def _buyer_data(account):
    return {
        "email": account.email,
        "email_verified": account.email_verified,
        "first_name": account.first_name,
        "last_name": account.last_name,
    }


def account_orders(account, store):
    """The store's checkout orders of this buyer: orders placed while signed in and, with
    a verified email, the guest orders with the same email."""
    mine = Q(buyer_account=account)
    if account.email_verified:
        mine |= Q(customer__email__iexact=account.email)
    return (
        Order.objects.filter(store=store, source=Order.Source.CHECKOUT)
        .filter(mine)
        .select_related("customer")
        .prefetch_related("items")
        .order_by("-created_at")
    )


def _disabled():
    return JsonResponse({"detail": "Buyer accounts are not enabled."}, status=404)


@extend_schema(
    responses={200: AccountStateSerializer, **errors(404)},
    summary="The signed-in buyer, if any",
    tags=["storefront"],
)
@storefront_api(["GET"])
def account_state(request, store_id):
    if _store_or_404(store_id) is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    account = oidc.current_buyer(request)
    return JsonResponse(
        {
            "enabled": settings.BUYER_ACCOUNTS_ENABLED,
            "account": _buyer_data(account) if account else None,
        }
    )


# Browser navigation (a redirect to Keycloak), like the panel's sign-in: not in the API schema.
@extend_schema(exclude=True)
@storefront_api(["GET"])
@rate_limit("sensitive", methods=("GET",))
def account_login(request, store_id):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    if _store_or_404(store_id) is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    url = oidc.start(
        request.session,
        store_id=str(store_id),
        next_path=request.GET.get("next", ""),
        register=request.GET.get("mode") == "register",
    )
    return HttpResponseRedirect(url)


# Keycloak redirects the browser here; not an API call.
@extend_schema(exclude=True)
@storefront_api(["GET"])
def auth_callback(request):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    flow = request.session.get(oidc.SESSION_FLOW) or {}
    back = flow.get("next", "/")  # already checked by safe_next() when the flow started
    try:
        _, back = oidc.finish(
            request.session,
            code=request.GET.get("code", ""),
            state=request.GET.get("state", ""),
        )
    except oidc.SignInError:
        return HttpResponseRedirect(f"{settings.STOREFRONT_BASE_URL}{back}?signin=failed")
    return HttpResponseRedirect(f"{settings.STOREFRONT_BASE_URL}{back}")


@extend_schema(
    request=None,
    responses={
        200: OpenApiResponse(
            response=OpenApiTypes.OBJECT, description='{"logout_url": "<Keycloak sign-out URL>"}'
        ),
        **errors(403, 404),
    },
    summary="Sign the buyer out (here and at Keycloak)",
    tags=["storefront"],
)
@storefront_api(["POST"])
def account_logout(request, store_id):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    return JsonResponse({"logout_url": oidc.sign_out(request.session, store_id=str(store_id))})


@extend_schema(
    responses={200: AccountOrderSerializer(many=True), **errors(401, 404)},
    summary="The signed-in buyer's orders in this store",
    tags=["storefront"],
)
@storefront_api(["GET"])
def account_order_list(request, store_id):
    from backend.apps.checkout.services import order_access_token

    store = _store_or_404(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    account = oidc.current_buyer(request)
    if account is None:
        return JsonResponse({"detail": "Sign in to see your orders."}, status=401)
    return JsonResponse(
        [
            {
                "id": str(order.id),
                "number": order.number,
                "created_at": order.created_at.isoformat(),
                "status": order.status,
                "payment_status": order.payment_status,
                "total": str(order.grand_total),
                "currency": order.currency,
                "items": sum(item.quantity for item in order.items.all()),
                "access_token": order_access_token(order),
            }
            for order in account_orders(account, store)[:100]
        ],
        safe=False,
    )
