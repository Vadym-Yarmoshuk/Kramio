import uuid

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.api import WRITE_ROLES, membership_required
from backend.apps.catalog.models import Category
from backend.apps.catalog.serializers import CategorySerializer
from backend.apps.stores.models import Store


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def categories(request):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    if request.method == "GET":
        queryset = Category.objects.filter(
            organization_id=membership.organization_id,
            status=Category.Status.ACTIVE,
        ).select_related("store", "parent")
        store_id = request.query_params.get("store_id")
        if store_id:
            try:
                store_id = str(uuid.UUID(store_id))
            except ValueError, AttributeError:
                return Response(
                    {"store_id": "Provide a valid store UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not Store.objects.filter(
                id=store_id,
                organization_id=membership.organization_id,
            ).exists():
                return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
            queryset = queryset.filter(store_id=store_id)
        serializer = CategorySerializer(
            queryset.order_by("name"),
            many=True,
            context={"organization": membership.organization},
        )
        return Response(serializer.data)

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot create categories."},
            status=status.HTTP_403_FORBIDDEN,
        )
    serializer = CategorySerializer(
        data=request.data,
        context={"organization": membership.organization},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            category = serializer.save(organization=membership.organization)
    except IntegrityError:
        return Response(
            {"slug": "This category slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        CategorySerializer(category, context={"organization": membership.organization}).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def category_detail(request, category_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    category = (
        Category.objects.filter(
            id=category_id,
            organization_id=membership.organization_id,
        )
        .select_related("store", "parent")
        .first()
    )
    if category is None:
        return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
    context = {"organization": membership.organization}
    if request.method == "GET":
        return Response(CategorySerializer(category, context=context).data)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update categories."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if request.method == "DELETE":
        if category.status != Category.Status.ARCHIVED:
            category.status = Category.Status.ARCHIVED
            category.save(update_fields=("status", "updated_at"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = CategorySerializer(category, data=request.data, partial=True, context=context)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            category = serializer.save()
    except IntegrityError:
        return Response(
            {"slug": "This category slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(CategorySerializer(category, context=context).data)
