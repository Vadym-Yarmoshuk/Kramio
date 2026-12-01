"""Bulk actions on the product list (plan U3.14): status and prices."""

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.openapi import errors
from backend.apps.tenancy.bulk import BulkIdsField, BulkResult, BulkResultSerializer
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.limits import LimitExceeded, Resource, enforce_limit
from backend.apps.tenancy.permissions import tenant_permissions

PERMISSIONS = tenant_permissions(Capability.MANAGE_CATALOG)
CENT = Decimal("0.01")


class BulkProductStatusSerializer(serializers.Serializer):
    product_ids = BulkIdsField()
    status = serializers.ChoiceField(choices=Product.Status.choices)


class BulkProductPricesSerializer(serializers.Serializer):
    product_ids = BulkIdsField()
    mode = serializers.ChoiceField(
        choices=[("percent", "Change by a percentage"), ("set", "Set an amount")]
    )
    value = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="percent: -90 to 1000 (10 raises prices by 10%); set: the new price",
    )

    def validate(self, attrs):
        value, mode = attrs["value"], attrs["mode"]
        if mode == "percent" and not Decimal("-90") <= value <= Decimal("1000"):
            raise serializers.ValidationError({"value": "Use a percentage from -90 to 1000."})
        if mode == "set" and value < 0:
            raise serializers.ValidationError({"value": "A price cannot be negative."})
        return attrs


def _products(request, ids):
    tenant = current_tenant(request)
    found = Product.objects.for_tenant(tenant).select_related("store").filter(id__in=ids)
    return tenant, {product.id: product for product in found}


@extend_schema(
    request=BulkProductStatusSerializer,
    responses={200: BulkResultSerializer, **errors(400, 403)},
    summary="Change the status of up to 200 products",
    description="Each product on its own; the answer lists the products left unchanged.",
)
@api_view(["POST"])
@permission_classes(PERMISSIONS)
def bulk_product_status(request):
    serializer = BulkProductStatusSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    ids, target = serializer.validated_data["product_ids"], serializer.validated_data["status"]
    tenant, products = _products(request, ids)
    result = BulkResult()
    for product_id in ids:
        product = products.get(product_id)
        if product is None:
            result.not_found += 1
            continue
        if product.status == target:
            result.skip(product.id, product.name, f"The product is already {target}.")
            continue
        if product.status == Product.Status.ARCHIVED:
            # Archived products do not count against plan limits; bringing one back does.
            try:
                enforce_limit(tenant.organization, Resource.PRODUCTS)
            except LimitExceeded as exc:
                detail = exc.detail
                message = detail["detail"] if isinstance(detail, dict) else detail
                result.skip(product.id, product.name, str(message))
                continue
        product.status = target
        product.save(update_fields=("status", "updated_at"))
        result.changed += 1
    return Response(result.data())


@extend_schema(
    request=BulkProductPricesSerializer,
    responses={200: BulkResultSerializer, **errors(400, 403)},
    summary="Change the prices of up to 200 products in their store's currency",
    description=(
        "Every active variant of each product: by a percentage (rounded to 0.01; a variant "
        "without a price in the store currency is left out) or to one amount (a missing "
        "price is created)."
    ),
)
@api_view(["POST"])
@permission_classes(PERMISSIONS)
def bulk_product_prices(request):
    serializer = BulkProductPricesSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    ids, mode, value = data["product_ids"], data["mode"], data["value"]
    _, products = _products(request, ids)
    result = BulkResult()
    for product_id in ids:
        product = products.get(product_id)
        if product is None:
            result.not_found += 1
            continue
        currency = product.store.default_currency
        variants = list(
            ProductVariant.objects.filter(product=product, status=ProductVariant.Status.ACTIVE)
        )
        if not variants:
            result.skip(product.id, product.name, "The product has no active variants.")
            continue
        changed = 0
        with transaction.atomic():
            for variant in variants:
                price = (
                    Price.objects.select_for_update()
                    .filter(variant=variant, currency=currency)
                    .first()
                )
                if mode == "percent":
                    if price is None:
                        continue
                    price.amount = (price.amount * (100 + value) / 100).quantize(
                        CENT, rounding=ROUND_HALF_UP
                    )
                    price.save(update_fields=("amount", "updated_at"))
                elif price is None:
                    Price.objects.create(
                        organization_id=product.organization_id,
                        variant=variant,
                        amount=value,
                        currency=currency,
                    )
                else:
                    price.amount = value
                    price.save(update_fields=("amount", "updated_at"))
                changed += 1
        if changed:
            result.changed += 1
        else:
            result.skip(product.id, product.name, f"The product has no price in {currency}.")
    return Response(result.data())
