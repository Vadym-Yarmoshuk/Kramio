import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from backend.apps.catalog.models import Product
from backend.apps.catalog.search import search_products
from backend.apps.catalog.serializers import ProductSerializer
from backend.apps.openapi import errors, paginated
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.limits import Resource, enforce_limit
from backend.apps.tenancy.permissions import tenant_permissions

CATALOG_PERMISSIONS = tenant_permissions(Capability.MANAGE_CATALOG)


class ProductPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


@extend_schema(
    methods=["GET"],
    parameters=[
        OpenApiParameter("store_id", str, description="Limit to one store (UUID)"),
        OpenApiParameter(
            "search",
            str,
            description="Name and description (typos and Polish letters tolerated), slug, "
            "exact SKU; best matches first",
        ),
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="Up to 100"),
    ],
    responses={200: paginated("PaginatedProductList", ProductSerializer), **errors(400, 404)},
    summary="List products",
    operation_id="products_list",
)
@extend_schema(
    methods=["POST"],
    request=ProductSerializer,
    responses={201: ProductSerializer, **errors(400, 403, 409)},
    summary="Create a draft product",
)
@api_view(["GET", "POST"])
@permission_classes(CATALOG_PERMISSIONS)
def products(request):
    tenant = current_tenant(request)
    context = {"organization": tenant.organization}

    if request.method == "GET":
        queryset = (
            Product.objects.for_tenant(tenant)
            .select_related("store", "created_by")
            .prefetch_related("categories")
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
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = search_products(
                queryset, search, extra_text=Q(slug__icontains=search)
            ).order_by("-search_rank", "-created_at", "name")
        else:
            queryset = queryset.order_by("-created_at", "name")
        paginator = ProductPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = ProductSerializer(page, many=True, context=context)
        return paginator.get_paginated_response(serializer.data)

    serializer = ProductSerializer(data=request.data, context=context)
    serializer.is_valid(raise_exception=True)
    enforce_limit(tenant.organization, Resource.PRODUCTS)
    try:
        with transaction.atomic():
            product = serializer.save(organization=tenant.organization, created_by=request.user)
    except IntegrityError:
        return Response(
            {"slug": "This product slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        ProductSerializer(product, context=context).data, status=status.HTTP_201_CREATED
    )


@extend_schema(
    methods=["GET", "PATCH"],
    request=ProductSerializer,
    responses={200: ProductSerializer, **errors(400, 403, 404, 409)},
    summary="Get or update a product",
)
@extend_schema(
    methods=["DELETE"], responses={204: None, **errors(403, 404)}, summary="Archive a product"
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes(CATALOG_PERMISSIONS)
def product_detail(request, product_id):
    tenant = current_tenant(request)
    product = (
        Product.objects.for_tenant(tenant)
        .filter(id=product_id)
        .select_related("store", "created_by")
        .prefetch_related("categories")
        .first()
    )
    if product is None:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    context = {"organization": tenant.organization}
    if request.method == "GET":
        return Response(ProductSerializer(product, context=context).data)

    if request.method == "DELETE":
        if product.status != Product.Status.ARCHIVED:
            product.status = Product.Status.ARCHIVED
            product.save(update_fields=("status", "updated_at"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductSerializer(product, data=request.data, partial=True, context=context)
    serializer.is_valid(raise_exception=True)
    # Archived products do not count against plan limits; bringing one back does.
    new_status = serializer.validated_data.get("status", product.status)
    if product.status == Product.Status.ARCHIVED and new_status != Product.Status.ARCHIVED:
        enforce_limit(tenant.organization, Resource.PRODUCTS)
    try:
        with transaction.atomic():
            product = serializer.save()
    except IntegrityError:
        return Response(
            {"slug": "This product slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(ProductSerializer(product, context=context).data)
