from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from django.db import IntegrityError, transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from backend.apps.catalog.api import CATALOG_PERMISSIONS
from backend.apps.catalog.image_serializers import (
    ProductImageSerializer,
    ProductImageUpdateSerializer,
    ProductImageUploadSerializer,
    safe_original_filename,
)
from backend.apps.catalog.media import (
    IMAGE_FORMATS,
    STORAGE_ERRORS,
    image_response,
    requested_width,
)
from backend.apps.catalog.models import Product, ProductImage
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object
from backend.apps.catalog.renditions import pick, storage_keys
from backend.apps.events.services import record_event
from backend.apps.openapi import errors
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import TenantMember


@extend_schema(
    methods=["GET"],
    responses={200: ProductImageSerializer(many=True), **errors(404)},
    summary="List a product's images",
)
@extend_schema(
    methods=["POST"],
    request={"multipart/form-data": ProductImageUploadSerializer},
    responses={201: ProductImageSerializer, **errors(400, 403, 404, 409, 503)},
    summary="Upload a product image (PNG, JPEG, WebP; 10 MB max)",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
@parser_classes([MultiPartParser, FormParser])
def product_images(request, product_id):
    tenant = current_tenant(request)

    product = (
        Product.objects.for_tenant(tenant).filter(id=product_id).select_related("store").first()
    )
    if product is None:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        images = product.images.order_by("position", "created_at")
        serializer = ProductImageSerializer(
            images,
            many=True,
            context={"request": request},
        )
        return Response(serializer.data)

    serializer = ProductImageUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    uploaded_file = serializer.validated_data["image"]
    image_metadata = serializer.context["image_metadata"]
    image_format = image_metadata["format"]
    extension, content_type = IMAGE_FORMATS[image_format]
    original_filename = safe_original_filename(uploaded_file.name)
    storage_key = (
        f"organizations/{tenant.organization_id}/stores/{product.store_id}/"
        f"products/{product.id}/{uuid4().hex}.{extension}"
    )
    try:
        upload_private_object(
            key=storage_key,
            file=uploaded_file,
            content_type=content_type,
        )
    except STORAGE_ERRORS:
        return Response(
            {"detail": "Image storage is unavailable. Check RustFS and its credentials."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    try:
        with transaction.atomic():
            image = ProductImage.objects.create(
                organization=tenant.organization,
                product=product,
                storage_key=storage_key,
                original_filename=original_filename,
                content_type=content_type,
                size_bytes=uploaded_file.size,
                width=image_metadata["width"],
                height=image_metadata["height"],
                alt_text=serializer.validated_data.get("alt_text", "").strip(),
                position=serializer.validated_data.get("position", 0),
                created_by=request.user,
            )
            # Renditions (smaller WebP copies) are made in the background.
            record_event(
                event_type="product_image.uploaded",
                aggregate_type="product_image",
                aggregate_id=image.id,
                organization_id=tenant.organization_id,
                store_id=product.store_id,
            )
    except IntegrityError:
        try:
            delete_private_object(storage_key)
        except STORAGE_ERRORS:
            pass
        return Response(
            {"detail": "Image metadata could not be saved."},
            status=status.HTTP_409_CONFLICT,
        )

    return Response(
        ProductImageSerializer(image, context={"request": request}).data,
        status=status.HTTP_201_CREATED,
    )


IMAGE_WIDTH_PARAMETER = OpenApiParameter(
    "w",
    int,
    description=(
        "Wanted width in px: the smallest WebP rendition at least this wide, or the original"
    ),
)


@extend_schema(
    parameters=[IMAGE_WIDTH_PARAMETER],
    responses={
        (200, "image/*"): OpenApiResponse(OpenApiTypes.BINARY, description="The image file"),
        **errors(400, 404, 503),
    },
    summary="Download a product image (members only)",
)
@api_view(["GET"])
@permission_classes([TenantMember])
def product_image_content(request, image_id):
    tenant = current_tenant(request)
    image = ProductImage.objects.for_tenant(tenant).filter(id=image_id).first()
    if image is None:
        return Response({"detail": "Product image not found."}, status=status.HTTP_404_NOT_FOUND)
    try:
        width = requested_width(request)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    try:
        response = image_response(
            image,
            cache_control="private, no-store",
            rendition=pick(image, width) if width else None,
        )
    except STORAGE_ERRORS:
        return Response(
            {"detail": "The product image is temporarily unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    response["Content-Disposition"] = (
        f"inline; filename*=UTF-8''{quote(Path(image.original_filename).name)}"
    )
    return response


@extend_schema(
    methods=["PATCH"],
    request=ProductImageUpdateSerializer,
    responses={200: ProductImageSerializer, **errors(400, 403, 404)},
    summary="Update an image's alt text or position",
)
@extend_schema(
    methods=["DELETE"], responses={204: None, **errors(403, 404, 503)}, summary="Delete an image"
)
@api_view(["PATCH", "DELETE"])
@permission_classes(CATALOG_PERMISSIONS)
def product_image_detail(request, image_id):
    tenant = current_tenant(request)
    image = ProductImage.objects.for_tenant(tenant).filter(id=image_id).first()
    if image is None:
        return Response({"detail": "Product image not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "DELETE":
        try:
            for key in storage_keys(image):  # the original and its renditions
                delete_private_object(key)
        except STORAGE_ERRORS:
            return Response(
                {"detail": "The image could not be removed from object storage."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        image.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductImageUpdateSerializer(image, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(ProductImageSerializer(image, context={"request": request}).data)
