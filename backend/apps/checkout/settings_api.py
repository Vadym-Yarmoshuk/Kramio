"""Merchant API for a store's checkout settings and shipping methods."""

import re
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils.text import slugify
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.checkout.models import CheckoutSettings, ShippingMethod
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.stores.api import WRITE_ROLES, active_membership, missing_active_organization
from backend.apps.stores.models import Store

COUNTRY = re.compile(r"^[A-Z]{2}$")


class CheckoutSettingsSerializer(serializers.ModelSerializer):
    vat_rate_percent = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=Decimal("99.99")
    )
    shipping_countries = serializers.ListField(
        child=serializers.CharField(max_length=2), allow_empty=True
    )

    class Meta:
        model = CheckoutSettings
        fields = (
            "vat_rate_percent",
            "shipping_countries",
            "bank_transfer_enabled",
            "bank_recipient",
            "bank_account",
            "bank_transfer_due_days",
            "terms_url",
            "terms_version",
            "withdrawal_days",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate_shipping_countries(self, value):
        codes = sorted({code.strip().upper() for code in value})
        if any(not COUNTRY.match(code) for code in codes):
            raise serializers.ValidationError("Use two-letter country codes, such as PL.")
        return codes

    def validate(self, attrs):
        enabled = attrs.get(
            "bank_transfer_enabled", getattr(self.instance, "bank_transfer_enabled", False)
        )
        account = attrs.get("bank_account", getattr(self.instance, "bank_account", ""))
        if enabled and not account.strip():
            raise serializers.ValidationError(
                {"bank_account": "Enter the account number or turn bank transfer off."}
            )
        return attrs


class ShippingMethodSerializer(serializers.ModelSerializer):
    code = serializers.SlugField(max_length=50, required=False, allow_blank=True)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    free_from = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )

    class Meta:
        model = ShippingMethod
        fields = ("id", "code", "name", "price", "free_from", "is_active", "position")
        read_only_fields = ("id",)

    def validate(self, attrs):
        if not attrs.get("code") and not self.instance:
            attrs["code"] = slugify(attrs.get("name", "")).replace("-", "_")[:50]
        if "code" in attrs and not attrs["code"]:
            raise serializers.ValidationError({"code": "Provide a name or code."})
        return attrs


def _store_for_writer(request, store_id):
    """Returns (store, error_response). Reads are open to members; writes need WRITE_ROLES."""
    membership = active_membership(request)
    if membership is None:
        return None, missing_active_organization()
    store = Store.objects.filter(id=store_id, organization=membership.organization).first()
    if store is None:
        return None, Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method != "GET" and membership.role not in WRITE_ROLES:
        return None, Response(
            {"detail": "Your organization role cannot change store settings."},
            status=status.HTTP_403_FORBIDDEN,
        )
    return store, None


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def store_checkout_settings(request, store_id):
    store, error = _store_for_writer(request, store_id)
    if error:
        return error
    settings_row = checkout_settings(store)
    if request.method == "GET":
        return Response(CheckoutSettingsSerializer(settings_row).data)
    serializer = CheckoutSettingsSerializer(settings_row, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def store_shipping_methods(request, store_id):
    store, error = _store_for_writer(request, store_id)
    if error:
        return error
    checkout_settings(store)  # seeds the default methods for a new store
    if request.method == "GET":
        methods = ShippingMethod.objects.filter(store=store)
        return Response(ShippingMethodSerializer(methods, many=True).data)
    serializer = ShippingMethodSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            method = serializer.save(store=store)
    except IntegrityError:
        return Response({"code": "This code is already used in this store."}, status=409)
    return Response(ShippingMethodSerializer(method).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def store_shipping_method_detail(request, store_id, method_id):
    store, error = _store_for_writer(request, store_id)
    if error:
        return error
    method = ShippingMethod.objects.filter(id=method_id, store=store).first()
    if method is None:
        return Response({"detail": "Shipping method not found."}, status=404)
    if request.method == "DELETE":
        # Orders keep a snapshot of the method name, so deleting is safe.
        method.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = ShippingMethodSerializer(method, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            serializer.save()
    except IntegrityError:
        return Response({"code": "This code is already used in this store."}, status=409)
    return Response(serializer.data)
