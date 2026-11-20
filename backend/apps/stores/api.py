from uuid import uuid4

from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from backend.apps.catalog.image_serializers import ProductImageUploadSerializer
from backend.apps.catalog.media import IMAGE_FORMATS, STORAGE_ERRORS
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object
from backend.apps.openapi import errors
from backend.apps.stores.models import Store
from backend.apps.stores.serializers import StoreSerializer
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.limits import Resource, enforce_limit
from backend.apps.tenancy.permissions import tenant_permissions

STORE_PERMISSIONS = tenant_permissions(Capability.MANAGE_STORES)


def tenant_store_or_none(request, store_id):
    """Store of the current tenant, or None (used by store-scoped endpoints)."""
    return Store.objects.for_tenant(current_tenant(request)).filter(id=store_id).first()


@extend_schema(methods=["GET"], responses=StoreSerializer(many=True), summary="List stores")
@extend_schema(
    methods=["POST"],
    request=StoreSerializer,
    responses={201: StoreSerializer, **errors(400, 403, 409)},
    summary="Create a store",
)
@api_view(["GET", "POST"])
@permission_classes(STORE_PERMISSIONS)
def stores(request):
    tenant = current_tenant(request)

    if request.method == "GET":
        queryset = Store.objects.for_tenant(tenant).order_by("name")
        return Response(StoreSerializer(queryset, many=True).data)

    serializer = StoreSerializer(data=request.data, context={"organization": tenant.organization})
    serializer.is_valid(raise_exception=True)
    enforce_limit(tenant.organization, Resource.STORES)
    try:
        with transaction.atomic():
            store = serializer.save(organization=tenant.organization)
    except IntegrityError:
        return Response(
            {"slug": "This store slug is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(StoreSerializer(store).data, status=status.HTTP_201_CREATED)


@extend_schema(
    request=StoreSerializer,
    responses={200: StoreSerializer, **errors(400, 403, 404, 409)},
    summary="Get or update a store",
)
@api_view(["GET", "PATCH"])
@permission_classes(STORE_PERMISSIONS)
def store_detail(request, store_id):
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(StoreSerializer(store).data)

    serializer = StoreSerializer(
        store,
        data=request.data,
        partial=True,
        context={"organization": current_tenant(request).organization},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            store = serializer.save()
    except IntegrityError:
        return Response(
            {"slug": "This store slug is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(StoreSerializer(store).data)


@extend_schema(
    methods=["POST"],
    request={
        "multipart/form-data": inline_serializer(
            name="StoreLogoUpload", fields={"image": serializers.ImageField()}
        )
    },
    responses={200: StoreSerializer, **errors(400, 403, 404, 503)},
    summary="Upload the storefront logo (PNG, JPEG, WebP)",
)
@extend_schema(
    methods=["DELETE"],
    request=None,
    responses={200: StoreSerializer, **errors(403, 404)},
    summary="Remove the storefront logo",
)
@api_view(["POST", "DELETE"])
@permission_classes(STORE_PERMISSIONS)
@parser_classes([MultiPartParser, FormParser])
def store_logo(request, store_id):
    """Upload (multipart field `image`) or remove the storefront logo."""
    store = tenant_store_or_none(request, store_id)
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

    previous_key = store.logo_storage_key
    if request.method == "DELETE":
        store.logo_storage_key = ""
        store.logo_content_type = ""
        store.logo_size_bytes = 0
        store.logo_updated_at = timezone.now()
    else:
        serializer = ProductImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = serializer.validated_data["image"]
        extension, content_type = IMAGE_FORMATS[serializer.context["image_metadata"]["format"]]
        key = (
            f"organizations/{store.organization_id}/stores/{store.id}/branding/"
            f"logo-{uuid4().hex}.{extension}"
        )
        try:
            upload_private_object(key=key, file=uploaded, content_type=content_type)
        except STORAGE_ERRORS:
            return Response(
                {"detail": "Image storage is unavailable. Check RustFS and its credentials."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        store.logo_storage_key = key
        store.logo_content_type = content_type
        store.logo_size_bytes = uploaded.size
        store.logo_updated_at = timezone.now()
    store.save(
        update_fields=(
            "logo_storage_key",
            "logo_content_type",
            "logo_size_bytes",
            "logo_updated_at",
            "updated_at",
        )
    )
    if previous_key and previous_key != store.logo_storage_key:
        try:
            delete_private_object(previous_key)
        except STORAGE_ERRORS:
            pass  # An orphaned object is harmless; the row no longer points to it.
    return Response(StoreSerializer(store).data)
