from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.api import WRITE_ROLES, membership_required
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.catalog.serializers import PriceSerializer, ProductVariantSerializer


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def product_variants(request, product_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    product = Product.objects.filter(
        id=product_id,
        organization_id=membership.organization_id,
    ).first()
    if product is None:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    queryset = (
        ProductVariant.objects.filter(product=product).prefetch_related("prices").order_by("sku")
    )
    if request.method == "GET":
        serializer = ProductVariantSerializer(
            queryset,
            many=True,
            context={"organization": membership.organization},
        )
        return Response(serializer.data)

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot create product variants."},
            status=status.HTTP_403_FORBIDDEN,
        )
    serializer = ProductVariantSerializer(
        data=request.data,
        context={"organization": membership.organization},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            variant = serializer.save(
                organization=membership.organization,
                product=product,
            )
    except IntegrityError:
        return Response(
            {"sku": "This SKU is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        ProductVariantSerializer(variant, context={"organization": membership.organization}).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def product_variant_detail(request, variant_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    variant = (
        ProductVariant.objects.filter(
            id=variant_id,
            organization_id=membership.organization_id,
        )
        .prefetch_related("prices")
        .first()
    )
    if variant is None:
        return Response({"detail": "Product variant not found."}, status=status.HTTP_404_NOT_FOUND)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update product variants."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "DELETE":
        if variant.status != ProductVariant.Status.ARCHIVED:
            variant.status = ProductVariant.Status.ARCHIVED
            variant.save(update_fields=("status", "updated_at"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductVariantSerializer(
        variant,
        data=request.data,
        partial=True,
        context={"organization": membership.organization},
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
        ProductVariantSerializer(variant, context={"organization": membership.organization}).data
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def variant_prices(request, variant_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    variant = ProductVariant.objects.filter(
        id=variant_id,
        organization_id=membership.organization_id,
    ).first()
    if variant is None:
        return Response({"detail": "Product variant not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        queryset = Price.objects.filter(variant=variant).order_by("currency")
        return Response(PriceSerializer(queryset, many=True).data)

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot create prices."},
            status=status.HTTP_403_FORBIDDEN,
        )
    serializer = PriceSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            price = serializer.save(
                organization=membership.organization,
                variant=variant,
            )
    except IntegrityError:
        return Response(
            {"currency": "A price in this currency already exists for this variant."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(PriceSerializer(price).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def variant_price_detail(request, variant_id, price_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    price = Price.objects.filter(
        id=price_id,
        variant_id=variant_id,
        organization_id=membership.organization_id,
    ).first()
    if price is None:
        return Response({"detail": "Price not found."}, status=status.HTTP_404_NOT_FOUND)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update prices."},
            status=status.HTTP_403_FORBIDDEN,
        )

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
