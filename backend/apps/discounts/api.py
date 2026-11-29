"""Merchant API for a store's discount codes."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import RestrictedError
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.discounts.models import DiscountCode
from backend.apps.discounts.services import normalize_code, with_uses
from backend.apps.openapi import errors
from backend.apps.stores.api import STORE_PERMISSIONS, tenant_store_or_none

CODE_TAKEN = {"code": "This code is already used in this store."}


class DiscountCodeSerializer(serializers.ModelSerializer):
    code = serializers.RegexField(
        r"^[A-Za-z0-9_-]+$",
        max_length=40,
        error_messages={"invalid": "Use letters, digits, - and _ only."},
    )
    value = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False
    )
    min_items_total = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), required=False, allow_null=True
    )
    usage_limit = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    usage_limit_per_customer = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    times_used = serializers.IntegerField(
        read_only=True, help_text="Orders with this code that are not cancelled."
    )

    class Meta:
        model = DiscountCode
        fields = (
            "id",
            "code",
            "kind",
            "value",
            "min_items_total",
            "starts_at",
            "ends_at",
            "usage_limit",
            "usage_limit_per_customer",
            "is_active",
            "times_used",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_code(self, value):
        return normalize_code(value)

    def validate(self, attrs):
        def current(name, default=None):
            return attrs.get(name, getattr(self.instance, name, default))

        kind = current("kind")
        value = current("value", Decimal("0")) or Decimal("0")
        if kind == DiscountCode.Kind.PERCENT and not Decimal("0") < value <= Decimal("100"):
            raise serializers.ValidationError({"value": "Enter a percent from 0.01 to 100."})
        if kind == DiscountCode.Kind.AMOUNT and value <= 0:
            raise serializers.ValidationError({"value": "Enter an amount greater than 0."})
        if kind == DiscountCode.Kind.FREE_SHIPPING:
            attrs["value"] = Decimal("0")
        starts_at, ends_at = current("starts_at"), current("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "The end must be after the start."})
        return attrs


def _with_uses(store, discount_id):
    return with_uses(DiscountCode.objects.filter(store=store, id=discount_id)).first()


@extend_schema(
    methods=["GET"],
    responses={200: DiscountCodeSerializer(many=True), **errors(404)},
    summary="List a store's discount codes",
)
@extend_schema(
    methods=["POST"],
    request=DiscountCodeSerializer,
    responses={201: DiscountCodeSerializer, **errors(400, 403, 404, 409)},
    summary="Add a discount code",
)
@api_view(["GET", "POST"])
@permission_classes(STORE_PERMISSIONS)
def store_discount_codes(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        codes = with_uses(DiscountCode.objects.filter(store=store))
        return Response(DiscountCodeSerializer(codes, many=True).data)
    serializer = DiscountCodeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            discount = serializer.save(store=store, organization_id=store.organization_id)
    except IntegrityError:
        return Response(CODE_TAKEN, status=status.HTTP_409_CONFLICT)
    return Response(
        DiscountCodeSerializer(_with_uses(store, discount.id)).data,
        status=status.HTTP_201_CREATED,
    )


@extend_schema(
    methods=["PATCH"],
    request=DiscountCodeSerializer,
    responses={200: DiscountCodeSerializer, **errors(400, 403, 404, 409)},
    summary="Update a discount code",
)
@extend_schema(
    methods=["DELETE"],
    responses={204: None, **errors(403, 404, 409)},
    summary="Delete a discount code that no order used",
)
@api_view(["PATCH", "DELETE"])
@permission_classes(STORE_PERMISSIONS)
def store_discount_code_detail(request, store_id, discount_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    discount = DiscountCode.objects.filter(store=store, id=discount_id).first()
    if discount is None:
        return Response({"detail": "Discount code not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "DELETE":
        try:
            discount.delete()
        except RestrictedError:
            return Response(
                {"detail": "Orders used this code. Turn it off instead of deleting it."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = DiscountCodeSerializer(discount, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            serializer.save()
    except IntegrityError:
        return Response(CODE_TAKEN, status=status.HTTP_409_CONFLICT)
    return Response(DiscountCodeSerializer(_with_uses(store, discount.id)).data)
