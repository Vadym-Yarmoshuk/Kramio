import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.text import slugify
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from backend.apps.catalog.api import WRITE_ROLES, membership_required
from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.organizations.models import Membership

STOCK_WRITE_ROLES = (*WRITE_ROLES, Membership.Role.WAREHOUSE)


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ("id", "name", "slug", "created_at")
        read_only_fields = ("id", "slug", "created_at")


class AdjustmentSerializer(serializers.Serializer):
    warehouse_id = serializers.UUIDField()
    variant_id = serializers.UUIDField()
    delta = serializers.IntegerField()
    reason = serializers.CharField(max_length=255)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def warehouses(request):
    membership, error = membership_required(request)
    if error:
        return error
    qs = Warehouse.objects.filter(organization_id=membership.organization_id).order_by("name")
    if request.method == "GET":
        return Response(WarehouseSerializer(qs, many=True).data)
    if membership.role not in WRITE_ROLES:
        return Response({"detail": "Not allowed."}, status=403)
    name = str(request.data.get("name", "")).strip()
    slug = slugify(name)
    if not slug:
        return Response({"name": "Provide a valid warehouse name."}, status=400)
    try:
        warehouse = Warehouse.objects.create(
            organization_id=membership.organization_id, name=name, slug=slug
        )
    except IntegrityError:
        return Response({"name": "A warehouse with this name already exists."}, status=409)
    return Response(WarehouseSerializer(warehouse).data, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def inventory(request):
    membership, error = membership_required(request)
    if error:
        return error
    qs = StockItem.objects.filter(organization_id=membership.organization_id).select_related(
        "warehouse", "variant", "variant__product"
    )
    return Response(
        [
            {
                "id": str(i.id),
                "warehouse_id": str(i.warehouse_id),
                "warehouse": i.warehouse.name,
                "variant_id": str(i.variant_id),
                "sku": i.variant.sku,
                "product": i.variant.product.name,
                "quantity": i.quantity,
                "reserved_quantity": i.reserved_quantity,
            }
            for i in qs.order_by("warehouse__name", "variant__sku")
        ]
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def inventory_movements(request):
    membership, error = membership_required(request)
    if error:
        return error
    qs = StockMovement.objects.filter(organization_id=membership.organization_id).select_related(
        "stock_item__warehouse", "stock_item__variant__product", "created_by"
    )
    return Response(
        [
            {
                "id": str(movement.id),
                "warehouse": movement.stock_item.warehouse.name,
                "sku": movement.stock_item.variant.sku,
                "product": movement.stock_item.variant.product.name,
                "delta": movement.delta,
                "reason": movement.reason,
                "created_by": movement.created_by.email,
                "created_at": movement.created_at,
            }
            for movement in qs.order_by("-created_at")[:100]
        ]
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def adjust_stock(request):
    membership, error = membership_required(request)
    if error:
        return error
    if membership.role not in STOCK_WRITE_ROLES:
        return Response({"detail": "Not allowed."}, status=403)
    serializer = AdjustmentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if data["delta"] == 0 or not data["reason"].strip():
        return Response({"detail": "A non-zero delta and reason are required."}, status=400)
    warehouse = Warehouse.objects.filter(
        id=data["warehouse_id"], organization_id=membership.organization_id
    ).first()
    variant = ProductVariant.objects.filter(
        id=data["variant_id"], organization_id=membership.organization_id
    ).first()
    if warehouse is None or variant is None:
        return Response(
            {"detail": "Warehouse or variant not found in this organization."}, status=404
        )
    try:
        with transaction.atomic():
            item, _ = StockItem.objects.select_for_update().get_or_create(
                organization_id=membership.organization_id,
                warehouse=warehouse,
                variant=variant,
            )
            quantity = item.quantity + data["delta"]
            if quantity < item.reserved_quantity:
                return Response(
                    {"detail": "Adjustment would reduce stock below reserved quantity."}, status=409
                )
            item.quantity = quantity
            item.save(update_fields=("quantity",))
            movement = StockMovement.objects.create(
                organization_id=membership.organization_id,
                stock_item=item,
                delta=data["delta"],
                reason=data["reason"].strip(),
                created_by=request.user,
            )
    except IntegrityError:
        return Response({"detail": "Concurrent stock update; retry the adjustment."}, status=409)
    return Response({"movement_id": str(movement.id), "quantity": item.quantity}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def inventory_variants(request):
    """Variants that can hold stock, for pickers in the panel (first 100 matches)."""
    membership, error = membership_required(request)
    if error:
        return error
    queryset = ProductVariant.objects.filter(
        organization_id=membership.organization_id,
        status=ProductVariant.Status.ACTIVE,
        product__status__in=(Product.Status.DRAFT, Product.Status.ACTIVE),
    ).select_related("product")
    store_id = request.query_params.get("store_id")
    if store_id:
        try:
            queryset = queryset.filter(product__store_id=uuid.UUID(store_id))
        except ValueError:
            return Response({"store_id": "Provide a valid store ID."}, status=400)
    search = request.query_params.get("search", "").strip()
    if search:
        queryset = queryset.filter(Q(sku__icontains=search) | Q(product__name__icontains=search))
    return Response(
        [
            {
                "id": str(variant.id),
                "sku": variant.sku,
                "product": variant.product.name,
                "product_type": variant.product.product_type,
            }
            for variant in queryset.order_by("product__name", "sku")[:100]
        ]
    )
