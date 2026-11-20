import uuid

from django.db import IntegrityError, transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.api import CATALOG_PERMISSIONS
from backend.apps.catalog.models import Category
from backend.apps.catalog.serializers import CategorySerializer
from backend.apps.openapi import errors
from backend.apps.stores.models import Store
from backend.apps.tenancy.context import current_tenant


@extend_schema(
    methods=["GET"],
    parameters=[OpenApiParameter("store_id", str, description="Limit to one store (UUID)")],
    responses={200: CategorySerializer(many=True), **errors(400, 404)},
    summary="List active categories",
)
@extend_schema(
    methods=["POST"],
    request=CategorySerializer,
    responses={201: CategorySerializer, **errors(400, 403, 409)},
    summary="Create a category",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
def categories(request):
    tenant = current_tenant(request)
    context = {"organization": tenant.organization}

    if request.method == "GET":
        queryset = (
            Category.objects.for_tenant(tenant)
            .filter(status=Category.Status.ACTIVE)
            .select_related("store", "parent")
        )
        store_id = request.query_params.get("store_id")
        if store_id:
            try:
                store_id = str(uuid.UUID(store_id))
            except ValueError, AttributeError:
                return Response(
                    {"store_id": "Provide a valid store UUID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not Store.objects.for_tenant(tenant).filter(id=store_id).exists():
                return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
            queryset = queryset.filter(store_id=store_id)
        serializer = CategorySerializer(queryset.order_by("name"), many=True, context=context)
        return Response(serializer.data)

    serializer = CategorySerializer(data=request.data, context=context)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            category = serializer.save(organization=tenant.organization)
    except IntegrityError:
        return Response(
            {"slug": "This category slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        CategorySerializer(category, context=context).data, status=status.HTTP_201_CREATED
    )


@extend_schema(
    methods=["GET", "PATCH"],
    request=CategorySerializer,
    responses={200: CategorySerializer, **errors(400, 403, 404, 409)},
    summary="Get or update a category",
)
@extend_schema(
    methods=["DELETE"], responses={204: None, **errors(403, 404)}, summary="Archive a category"
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes(CATALOG_PERMISSIONS)
def category_detail(request, category_id):
    tenant = current_tenant(request)
    category = (
        Category.objects.for_tenant(tenant)
        .filter(id=category_id)
        .select_related("store", "parent")
        .first()
    )
    if category is None:
        return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
    context = {"organization": tenant.organization}
    if request.method == "GET":
        return Response(CategorySerializer(category, context=context).data)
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
