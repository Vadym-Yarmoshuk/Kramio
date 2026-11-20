from uuid import uuid4

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.image_serializers import ProductImageUploadSerializer
from backend.apps.catalog.media import IMAGE_FORMATS, STORAGE_ERRORS
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store
from backend.apps.stores.serializers import StoreSerializer

WRITE_ROLES = (Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.MANAGER)


def active_membership(request):
    organization_id = request.session.get("active_organization_id")
    if not organization_id:
        return None
    return (
        Membership.objects.select_related("organization")
        .filter(
            organization_id=organization_id,
            organization__status=Organization.Status.ACTIVE,
            user=request.user,
            status=Membership.Status.ACTIVE,
        )
        .first()
    )


def missing_active_organization():
    return Response(
        {"detail": "Select an active organization before accessing its stores."},
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def stores(request):
    membership = active_membership(request)
    if membership is None:
        return missing_active_organization()

    if request.method == "GET":
        queryset = Store.objects.filter(organization_id=membership.organization_id).order_by("name")
        return Response(StoreSerializer(queryset, many=True).data)

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot create stores."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = StoreSerializer(
        data=request.data, context={"organization": membership.organization}
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            store = serializer.save(organization=membership.organization)
    except IntegrityError:
        return Response(
            {"slug": "This store slug is already in use in this organization."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(StoreSerializer(store).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def store_detail(request, store_id):
    membership = active_membership(request)
    if membership is None:
        return missing_active_organization()

    store = Store.objects.filter(
        id=store_id,
        organization_id=membership.organization_id,
    ).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(StoreSerializer(store).data)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update stores."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = StoreSerializer(
        store,
        data=request.data,
        partial=True,
        context={"organization": membership.organization},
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


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def store_logo(request, store_id):
    """Upload (multipart field `image`) or remove the storefront logo."""
    membership = active_membership(request)
    if membership is None:
        return missing_active_organization()
    store = Store.objects.filter(id=store_id, organization=membership.organization).first()
    if store is None:
        return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update stores."},
            status=status.HTTP_403_FORBIDDEN,
        )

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
