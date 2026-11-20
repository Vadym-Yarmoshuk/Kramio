from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.api import WRITE_ROLES, membership_required
from backend.apps.catalog.image_serializers import (
    ProductImageSerializer,
    ProductImageUpdateSerializer,
    ProductImageUploadSerializer,
    safe_original_filename,
)
from backend.apps.catalog.media import IMAGE_FORMATS, STORAGE_ERRORS, image_response
from backend.apps.catalog.models import Product, ProductImage
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def product_images(request, product_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    product = (
        Product.objects.filter(
            id=product_id,
            organization_id=membership.organization_id,
        )
        .select_related("store")
        .first()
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

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot upload product images."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = ProductImageUploadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    uploaded_file = serializer.validated_data["image"]
    image_metadata = serializer.context["image_metadata"]
    image_format = image_metadata["format"]
    extension, content_type = IMAGE_FORMATS[image_format]
    original_filename = safe_original_filename(uploaded_file.name)
    storage_key = (
        f"organizations/{membership.organization_id}/stores/{product.store_id}/"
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
                organization=membership.organization,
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


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def product_image_content(request, image_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response
    image = ProductImage.objects.filter(
        id=image_id,
        organization_id=membership.organization_id,
    ).first()
    if image is None:
        return Response({"detail": "Product image not found."}, status=status.HTTP_404_NOT_FOUND)

    try:
        response = image_response(image, cache_control="private, no-store")
    except STORAGE_ERRORS:
        return Response(
            {"detail": "The product image is temporarily unavailable."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    response["Content-Disposition"] = (
        f"inline; filename*=UTF-8''{quote(Path(image.original_filename).name)}"
    )
    return response


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def product_image_detail(request, image_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response
    image = ProductImage.objects.filter(
        id=image_id,
        organization_id=membership.organization_id,
    ).first()
    if image is None:
        return Response({"detail": "Product image not found."}, status=status.HTTP_404_NOT_FOUND)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update product images."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "DELETE":
        try:
            delete_private_object(image.storage_key)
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
