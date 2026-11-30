from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.api import CATALOG_PERMISSIONS
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.catalog.serializers import PriceSerializer, ProductVariantSerializer
from backend.apps.openapi import errors
from backend.apps.tenancy.context import current_tenant


@extend_schema(
    methods=["GET"],
    responses={200: ProductVariantSerializer(many=True), **errors(404)},
    summary="List a product's variants (SKUs)",
)
@extend_schema(
    methods=["POST"],
    request=ProductVariantSerializer,
    responses={201: ProductVariantSerializer, **errors(400, 403, 404, 409)},
    summary="Add a variant",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
def product_variants(request, product_id):
    tenant = current_tenant(request)

    product = Product.objects.for_tenant(tenant).filter(id=product_id).first()
    if product is None:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    queryset = (
        ProductVariant.objects.filter(product=product).prefetch_related("prices").order_by("sku")
    )
    if request.method == "GET":
        serializer = ProductVariantSerializer(
            queryset,
            many=True,
            context={"organization": tenant.organization},
        )
        return Response(serializer.data)

    serializer = ProductVariantSerializer(
        data=request.data,
        context={"organization": tenant.organization, "store": product.store},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            variant = serializer.save(
                organization=tenant.organization,
                product=product,
            )
    except IntegrityError:
        return Response(
            {"sku": "This SKU is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        ProductVariantSerializer(variant, context={"organization": tenant.organization}).data,
        status=status.HTTP_201_CREATED,
    )


@extend_schema(
    methods=["PATCH"],
    request=ProductVariantSerializer,
    responses={200: ProductVariantSerializer, **errors(400, 403, 404, 409)},
    summary="Update a variant",
)
@extend_schema(
    methods=["DELETE"], responses={204: None, **errors(403, 404)}, summary="Archive a variant"
)
@api_view(["PATCH", "DELETE"])
@permission_classes(CATALOG_PERMISSIONS)
def product_variant_detail(request, variant_id):
    tenant = current_tenant(request)

    variant = (
        ProductVariant.objects.for_tenant(tenant)
        .filter(id=variant_id)
        .prefetch_related("prices")
        .first()
    )
    if variant is None:
        return Response({"detail": "Product variant not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "DELETE":
        if variant.status != ProductVariant.Status.ARCHIVED:
            variant.status = ProductVariant.Status.ARCHIVED
            variant.save(update_fields=("status", "updated_at"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductVariantSerializer(
        variant,
        data=request.data,
        partial=True,
        context={"organization": tenant.organization, "store": variant.product.store},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            variant = serializer.save()
    except IntegrityError:
        return Response(
            {"sku": "This SKU is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        ProductVariantSerializer(variant, context={"organization": tenant.organization}).data
    )


@extend_schema(
    methods=["GET"],
    responses={200: PriceSerializer(many=True), **errors(404)},
    summary="List a variant's prices",
)
@extend_schema(
    methods=["POST"],
    request=PriceSerializer,
    responses={201: PriceSerializer, **errors(400, 403, 404, 409)},
    summary="Add a price in a currency",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
def variant_prices(request, variant_id):
    tenant = current_tenant(request)

    variant = ProductVariant.objects.for_tenant(tenant).filter(id=variant_id).first()
    if variant is None:
        return Response({"detail": "Product variant not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        queryset = Price.objects.filter(variant=variant).order_by("currency")
        return Response(PriceSerializer(queryset, many=True).data)

    serializer = PriceSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            price = serializer.save(
                organization=tenant.organization,
                variant=variant,
            )
    except IntegrityError:
        return Response(
            {"currency": "A price in this currency already exists for this variant."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(PriceSerializer(price).data, status=status.HTTP_201_CREATED)


@extend_schema(
    request=PriceSerializer,
    responses={200: PriceSerializer, **errors(400, 403, 404, 409)},
    summary="Update a price",
)
@api_view(["PATCH"])
@permission_classes(CATALOG_PERMISSIONS)
def variant_price_detail(request, variant_id, price_id):
    tenant = current_tenant(request)

    price = Price.objects.for_tenant(tenant).filter(id=price_id, variant_id=variant_id).first()
    if price is None:
        return Response({"detail": "Price not found."}, status=status.HTTP_404_NOT_FOUND)

    serializer = PriceSerializer(price, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            price = serializer.save()
    except IntegrityError:
        return Response(
            {"currency": "A price in this currency already exists for this variant."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(PriceSerializer(price).data)
