import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.models import Product
from backend.apps.catalog.serializers import ProductSerializer
from backend.apps.organizations.models import Membership
from backend.apps.stores.api import active_membership
from backend.apps.stores.models import Store

WRITE_ROLES = (Membership.Role.OWNER, Membership.Role.ADMIN, Membership.Role.MANAGER)


class ProductPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def membership_required(request):
    membership = active_membership(request)
    if membership is None:
        return None, Response(
            {"detail": "Select an active organization before accessing products."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return membership, None


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def products(request):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    if request.method == "GET":
        queryset = (
            Product.objects.filter(
                organization_id=membership.organization_id,
            )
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
            if not Store.objects.filter(
                id=store_id,
                organization_id=membership.organization_id,
            ).exists():
                return Response({"detail": "Store not found."}, status=status.HTTP_404_NOT_FOUND)
            queryset = queryset.filter(store_id=store_id)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(slug__icontains=search)
                | Q(description__icontains=search)
            )
        queryset = queryset.order_by("-created_at", "name")
        paginator = ProductPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = ProductSerializer(
            page, many=True, context={"organization": membership.organization}
        )
        return paginator.get_paginated_response(serializer.data)

    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot create products."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = ProductSerializer(
        data=request.data,
        context={"organization": membership.organization},
    )
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            product = serializer.save(
                organization=membership.organization,
                created_by=request.user,
            )
    except IntegrityError:
        return Response(
            {"slug": "This product slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(
        ProductSerializer(product, context={"organization": membership.organization}).data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def product_detail(request, product_id):
    membership, error_response = membership_required(request)
    if error_response:
        return error_response

    product = (
        Product.objects.filter(
            id=product_id,
            organization_id=membership.organization_id,
        )
        .select_related("store", "created_by")
        .prefetch_related("categories")
        .first()
    )
    if product is None:
        return Response({"detail": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    context = {"organization": membership.organization}
    if request.method == "GET":
        return Response(ProductSerializer(product, context=context).data)
    if membership.role not in WRITE_ROLES:
        return Response(
            {"detail": "Your organization role cannot update products."},
            status=status.HTTP_403_FORBIDDEN,
        )

    if request.method == "DELETE":
        if product.status != Product.Status.ARCHIVED:
            product.status = Product.Status.ARCHIVED
            product.save(update_fields=("status", "updated_at"))
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ProductSerializer(product, data=request.data, partial=True, context=context)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            product = serializer.save()
    except IntegrityError:
        return Response(
            {"slug": "This product slug is already in use in this store."},
            status=status.HTTP_409_CONFLICT,
        )
    return Response(ProductSerializer(product, context=context).data)
