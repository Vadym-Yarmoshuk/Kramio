"""Storefront endpoints for buyer accounts: state, sign-in, callback, sign-out, orders."""

import json
from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers

from backend.apps.buyers import oidc
from backend.apps.buyers.models import BuyerAddress
from backend.apps.buyers.services import (
    AddressError,
    delete_account,
    export_account,
    save_address,
    set_default,
)
from backend.apps.carts.api import _json_body, _store_or_404
from backend.apps.checkout.serializers import AddressSerializer
from backend.apps.domains.services import origin, verified_hostname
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
    if request.store_domain:
        # A store's own domain: the sign-in runs on the platform host (Keycloak's one
        # callback is there) and comes back here with a handoff token.
        query = {key: request.GET[key] for key in ("next", "mode") if key in request.GET}
        url = f"{settings.STOREFRONT_BASE_URL}/api/v1/storefront/stores/{store_id}/account/login/"
        return HttpResponseRedirect(f"{url}?{urlencode(query)}" if query else url)
    url = oidc.start(
        request.session,
        store_id=str(store_id),
        next_path=request.GET.get("next", ""),
        register=request.GET.get("mode") == "register",
        domain=verified_hostname(store_id) or "",
    )
    return HttpResponseRedirect(url)


def _site(flow: dict) -> str:
    """Where the flow's storefront paths are: the store's domain while it is active, else
    the platform's storefront host."""
    domain = flow.get("domain", "")
    if domain and verified_hostname(flow.get("store_id")) == domain:
        return origin(domain)
    return settings.STOREFRONT_BASE_URL


# Keycloak redirects the browser here; not an API call.
@extend_schema(exclude=True)
@storefront_api(["GET"])
def auth_callback(request):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    flow = request.session.get(oidc.SESSION_FLOW) or {}
    if flow.get("delete"):
        return _deletion_done(request)
    back = flow.get("next", "/")  # already checked by safe_next() when the flow started
    site = _site(flow)
    moved_back = flow.get("domain") and site == settings.STOREFRONT_BASE_URL
    if moved_back:
        # The domain stopped being active during the sign-in: its short paths do not
        # exist on the platform host.
        back = f"/store/{flow['store_id']}/account"
    try:
        _, next_path = oidc.finish(
            request.session,
            code=request.GET.get("code", ""),
            state=request.GET.get("state", ""),
        )
    except oidc.SignInError:
        return HttpResponseRedirect(f"{site}{back}?signin=failed")
    if site != settings.STOREFRONT_BASE_URL:
        token = oidc.hand_off(
            request.session, store_id=flow["store_id"], domain=flow["domain"], next_path=next_path
        )
        return HttpResponseRedirect(f"{site}{oidc.HANDOFF_PATH}?{urlencode({'token': token})}")
    return HttpResponseRedirect(
        f"{settings.STOREFRONT_BASE_URL}{back if moved_back else next_path}"
    )


# The end of a sign-in for a store's own domain: a browser redirect, not an API call.
@extend_schema(exclude=True)
@storefront_api(["GET"])
@rate_limit("sensitive", methods=("GET",))
def auth_handoff(request):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    if not request.store_domain:
        return JsonResponse({"detail": "Not found."}, status=404)
    back = oidc.redeem(
        request.session,
        token=request.GET.get("token", ""),
        store_id=request.domain_store_id,
        domain=request.store_domain,
    )
    response = HttpResponseRedirect(back or "/account?signin=failed")
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


# Keycloak's account deletion page for a store on its own domain: it must start on the
# platform host, where Keycloak's callback is. A browser redirect, not an API call.
@extend_schema(exclude=True)
@storefront_api(["GET"])
@rate_limit("sensitive", methods=("GET",))
def auth_relay(request):
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    data = None if request.store_domain else oidc.take_relay(request.GET.get("token", ""))
    if data is None:
        return HttpResponseRedirect(f"{settings.STOREFRONT_BASE_URL}/")
    url = oidc.start(
        request.session,
        store_id=data["store_id"],
        next_path="/",
        delete=True,
        domain=data["domain"],
    )
    response = HttpResponseRedirect(url)
    response["Referrer-Policy"] = "no-referrer"
    return response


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


# --- Saved addresses --------------------------------------------------------------------


class SavedAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = BuyerAddress
        fields = ("id", *BuyerAddress.FIELDS, "is_default", "updated_at")


class SavedAddressInputSerializer(AddressSerializer):
    is_default = serializers.BooleanField(required=False, default=False)


def _signed_in_store(request, store_id):
    """(store, buyer, error response)."""
    store = _store_or_404(store_id)
    if store is None:
        return None, None, JsonResponse({"detail": "Store not found."}, status=404)
    buyer = oidc.current_buyer(request)
    if buyer is None:
        return store, None, JsonResponse({"detail": "Sign in first."}, status=401)
    return store, buyer, None


def _addresses(buyer, store):
    return BuyerAddress.objects.filter(buyer=buyer, organization_id=store.organization_id)


@extend_schema(
    methods=["GET"],
    responses={200: SavedAddressSerializer(many=True), **errors(401, 404)},
    summary="The signed-in buyer's saved addresses (this store's organization)",
    tags=["storefront"],
)
@extend_schema(
    methods=["POST"],
    request=SavedAddressInputSerializer,
    responses={201: SavedAddressSerializer, **errors(400, 401, 403, 404, 429)},
    summary="Save an address",
    tags=["storefront"],
)
@rate_limit("storefront_write")
@storefront_api(["GET", "POST"])
def account_addresses(request, store_id):
    store, buyer, error = _signed_in_store(request, store_id)
    if error:
        return error
    if request.method == "GET":
        return JsonResponse(
            SavedAddressSerializer(_addresses(buyer, store), many=True).data, safe=False
        )
    serializer = SavedAddressInputSerializer(data=_json_body(request) or {})
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    data = dict(serializer.validated_data)
    make_default = data.pop("is_default", False)
    try:
        address = save_address(buyer, store.organization_id, data, make_default=make_default)
    except AddressError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    return JsonResponse(SavedAddressSerializer(address).data, status=201)


@extend_schema(
    methods=["PATCH"],
    request=SavedAddressInputSerializer,
    responses={200: SavedAddressSerializer, **errors(400, 401, 403, 404, 429)},
    summary="Change a saved address or make it the default",
    tags=["storefront"],
)
@extend_schema(
    methods=["DELETE"],
    responses={204: None, **errors(401, 403, 404, 429)},
    summary="Delete a saved address",
    tags=["storefront"],
)
@rate_limit("storefront_write")
@storefront_api(["PATCH", "DELETE"])
def account_address_detail(request, store_id, address_id):
    store, buyer, error = _signed_in_store(request, store_id)
    if error:
        return error
    address = _addresses(buyer, store).filter(pk=address_id).first()
    if address is None:
        return JsonResponse({"detail": "Address not found."}, status=404)
    if request.method == "DELETE":
        was_default = address.is_default
        address.delete()
        if was_default and (successor := _addresses(buyer, store).first()) is not None:
            set_default(successor)
        return HttpResponse(status=204)
    current = {field: getattr(address, field) for field in BuyerAddress.FIELDS}
    serializer = SavedAddressInputSerializer(data={**current, **(_json_body(request) or {})})
    if not serializer.is_valid():
        return JsonResponse(serializer.errors, status=400)
    data = dict(serializer.validated_data)
    make_default = data.pop("is_default", False)
    for field in BuyerAddress.FIELDS:
        setattr(address, field, str(data.get(field, "")).strip())
    address.save()
    if make_default:
        set_default(address)
    return JsonResponse(SavedAddressSerializer(address).data)


# --- The buyer's own data (GDPR, plan U2.13b) -------------------------------------------


class AccountDeletionSerializer(serializers.Serializer):
    delete_url = serializers.CharField(
        help_text="Keycloak's page where the buyer confirms deleting the sign-in account."
    )


@extend_schema(
    responses={
        200: OpenApiResponse(response=OpenApiTypes.OBJECT, description="application/json file"),
        **errors(401, 404),
    },
    summary="Download the signed-in buyer's data (account, this store's addresses and orders)",
    tags=["storefront"],
)
@storefront_api(["GET"])
def account_export(request, store_id):
    store, buyer, error = _signed_in_store(request, store_id)
    if error:
        return error
    response = HttpResponse(
        json.dumps(export_account(buyer, store), ensure_ascii=False, indent=2),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="my-data.json"'
    response["Cache-Control"] = "no-store"
    return response


@extend_schema(
    request=None,
    responses={200: AccountDeletionSerializer, **errors(401, 403, 404, 429)},
    summary="Delete the buyer account, then confirm deleting the sign-in at Keycloak",
    tags=["storefront"],
)
@storefront_api(["POST"])
@rate_limit("sensitive")
def account_delete(request, store_id):
    """Deletes the account's data here at once (saved addresses in every store, carts;
    orders stay with the stores), signs the buyer out, and returns Keycloak's page that
    deletes the sign-in account after the buyer confirms."""
    if not settings.BUYER_ACCOUNTS_ENABLED:
        return _disabled()
    store, buyer, error = _signed_in_store(request, store_id)
    if error:
        return error
    delete_account(buyer)
    oidc.forget(request.session)
    if request.store_domain:
        token = oidc.relay_deletion(store_id=str(store.id), domain=request.store_domain)
        url = f"{settings.STOREFRONT_BASE_URL}{oidc.RELAY_PATH}?{urlencode({'token': token})}"
        return JsonResponse({"delete_url": url})
    url = oidc.start(
        request.session, store_id=str(store.id), next_path=f"/store/{store.id}", delete=True
    )
    return JsonResponse({"delete_url": url})


def _deletion_done(request):
    """Keycloak comes back after the deletion page: tell the storefront what happened."""
    flow = request.session.get(oidc.SESSION_FLOW) or {}
    try:
        store_id, deleted = oidc.finish_deletion(
            request.session,
            state=request.GET.get("state", ""),
            status=request.GET.get("kc_action_status", ""),
        )
    except oidc.SignInError:
        return HttpResponseRedirect(f"{settings.STOREFRONT_BASE_URL}/")
    result = "deleted" if deleted else "signin_kept"
    site = _site(flow)
    if site != settings.STOREFRONT_BASE_URL:
        return HttpResponseRedirect(f"{site}/account?account={result}")
    return HttpResponseRedirect(
        f"{settings.STOREFRONT_BASE_URL}/store/{store_id}/account?account={result}"
    )
