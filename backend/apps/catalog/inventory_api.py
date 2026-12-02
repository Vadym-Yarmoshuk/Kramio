import uuid

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.text import slugify
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.openapi import errors
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import TenantMember, allows


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ("id", "name", "slug", "priority", "sellable", "created_at")
        read_only_fields = ("id", "slug", "created_at")


class StockItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    warehouse_id = serializers.UUIDField()
    warehouse = serializers.CharField()
    variant_id = serializers.UUIDField()
    sku = serializers.CharField()
    product = serializers.CharField()
    quantity = serializers.IntegerField()
    reserved_quantity = serializers.IntegerField()


class StockMovementSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    warehouse = serializers.CharField()
    sku = serializers.CharField()
    product = serializers.CharField()
    delta = serializers.IntegerField()
    reason = serializers.CharField()
    created_by = serializers.EmailField()
    created_at = serializers.DateTimeField()


class AdjustmentResultSerializer(serializers.Serializer):
    movement_id = serializers.UUIDField()
    quantity = serializers.IntegerField()


class StockableVariantSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    sku = serializers.CharField()
    product = serializers.CharField()
    product_type = serializers.ChoiceField(choices=Product.Type.choices)


class WarehouseCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    priority = serializers.IntegerField(
        min_value=0,
        max_value=1000,
        default=100,
        help_text="Orders take stock from the lowest number first (plan U3.6).",
    )
    sellable = serializers.BooleanField(
        default=True,
        help_text="false: the stock is kept out of orders and storefront availability.",
    )


class WarehouseUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, required=False)
    priority = serializers.IntegerField(min_value=0, max_value=1000, required=False)
    sellable = serializers.BooleanField(required=False)


class AdjustmentSerializer(serializers.Serializer):
    warehouse_id = serializers.UUIDField()
    variant_id = serializers.UUIDField()
    delta = serializers.IntegerField()
    reason = serializers.CharField(max_length=255)


@extend_schema(methods=["GET"], responses=WarehouseSerializer(many=True), summary="List warehouses")
@extend_schema(
    methods=["POST"],
    request=WarehouseCreateSerializer,
    responses={201: WarehouseSerializer, **errors(400, 403, 409)},
    summary="Create a warehouse",
)
@api_view(["GET", "POST"])
@permission_classes([TenantMember, allows(Capability.MANAGE_WAREHOUSES)])
def warehouses(request):
    tenant = current_tenant(request)
    qs = Warehouse.objects.for_tenant(tenant).order_by("priority", "name")
    if request.method == "GET":
        return Response(WarehouseSerializer(qs, many=True).data)
    serializer = WarehouseCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    name = serializer.validated_data["name"].strip()
    slug = slugify(name)
    if not slug:
        return Response({"name": "Provide a valid warehouse name."}, status=400)
    try:
        warehouse = Warehouse.objects.create(
            organization_id=tenant.organization_id,
            name=name,
            slug=slug,
            priority=serializer.validated_data["priority"],
            sellable=serializer.validated_data["sellable"],
        )
    except IntegrityError:
        return Response({"name": "A warehouse with this name already exists."}, status=409)
    return Response(WarehouseSerializer(warehouse).data, status=201)


@extend_schema(
    request=WarehouseUpdateSerializer,
    responses={200: WarehouseSerializer, **errors(400, 403, 404, 409)},
    summary="Rename a warehouse or change its priority and whether it sells",
)
@api_view(["PATCH"])
@permission_classes([TenantMember, allows(Capability.MANAGE_WAREHOUSES)])
def warehouse_detail(request, warehouse_id):
    warehouse = (
        Warehouse.objects.for_tenant(current_tenant(request)).filter(id=warehouse_id).first()
    )
    if warehouse is None:
        return Response({"detail": "Warehouse not found."}, status=404)
    serializer = WarehouseUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if "name" in data:
        name = data["name"].strip()
        if not slugify(name):
            return Response({"name": "Provide a valid warehouse name."}, status=400)
        warehouse.name, warehouse.slug = name, slugify(name)
    for field in ("priority", "sellable"):
        if field in data:
            setattr(warehouse, field, data[field])
    try:
        with transaction.atomic():
            warehouse.save()
    except IntegrityError:
        return Response({"name": "A warehouse with this name already exists."}, status=409)
    return Response(WarehouseSerializer(warehouse).data)


@extend_schema(responses=StockItemSerializer(many=True), summary="Stock per warehouse and SKU")
@api_view(["GET"])
@permission_classes([TenantMember])
def inventory(request):
    tenant = current_tenant(request)
    qs = StockItem.objects.for_tenant(tenant).select_related(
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


@extend_schema(responses=StockMovementSerializer(many=True), summary="Latest 100 stock adjustments")
@api_view(["GET"])
@permission_classes([TenantMember])
def inventory_movements(request):
    tenant = current_tenant(request)
    qs = StockMovement.objects.for_tenant(tenant).select_related(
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


@extend_schema(
    request=AdjustmentSerializer,
    responses={201: AdjustmentResultSerializer, **errors(400, 403, 404, 409)},
    summary="Adjust stock with a reason (audited)",
)
@api_view(["POST"])
@permission_classes([TenantMember, allows(Capability.ADJUST_STOCK)])
def adjust_stock(request):
    tenant = current_tenant(request)
    serializer = AdjustmentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if data["delta"] == 0 or not data["reason"].strip():
        return Response({"detail": "A non-zero delta and reason are required."}, status=400)
    warehouse = Warehouse.objects.for_tenant(tenant).filter(id=data["warehouse_id"]).first()
    variant = ProductVariant.objects.for_tenant(tenant).filter(id=data["variant_id"]).first()
    if warehouse is None or variant is None:
        return Response(
            {"detail": "Warehouse or variant not found in this organization."}, status=404
        )
    try:
        with transaction.atomic():
            item, _ = StockItem.objects.select_for_update().get_or_create(
                organization_id=tenant.organization_id,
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
                organization_id=tenant.organization_id,
                stock_item=item,
                delta=data["delta"],
                reason=data["reason"].strip(),
                created_by=request.user,
            )
    except IntegrityError:
        return Response({"detail": "Concurrent stock update; retry the adjustment."}, status=409)
    return Response({"movement_id": str(movement.id), "quantity": item.quantity}, status=201)


@extend_schema(
    parameters=[
        OpenApiParameter("store_id", str, description="Limit to one store (UUID)"),
        OpenApiParameter("search", str, description="SKU or product name"),
    ],
    responses={200: StockableVariantSerializer(many=True), **errors(400)},
    summary="Variants that can hold stock (first 100)",
)
@api_view(["GET"])
@permission_classes([TenantMember])
def inventory_variants(request):
    """Variants that can hold stock, for pickers in the panel (first 100 matches)."""
    tenant = current_tenant(request)
    queryset = (
        ProductVariant.objects.for_tenant(tenant)
        .filter(
            status=ProductVariant.Status.ACTIVE,
            product__status__in=(Product.Status.DRAFT, Product.Status.ACTIVE),
        )
        .select_related("product")
    )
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
