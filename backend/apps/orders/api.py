import re
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from backend.apps.catalog.models import Price, ProductVariant
from backend.apps.checkout.services import product_rate
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.checkout.tax import tax_breakdown, total_vat
from backend.apps.events.services import record_event
from backend.apps.openapi import errors, paginated
from backend.apps.orders.models import (
    Customer,
    CustomerAddress,
    Order,
    OrderItem,
)
from backend.apps.orders.serializers import (
    CustomerAddressSerializer,
    CustomerSerializer,
    OrderCreateSerializer,
    OrderSerializer,
)
from backend.apps.orders.services import OrderRuleError, change_status
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import TenantMember, allows

ORDER_NUMBER = re.compile(r"[0-9a-fA-F]{4,10}")


def order_search(search: str) -> Q:
    """Orders by customer email or name, or by the start of the order number."""
    condition = (
        Q(customer__email__icontains=search)
        | Q(customer__first_name__icontains=search)
        | Q(customer__last_name__icontains=search)
    )
    if ORDER_NUMBER.fullmatch(search):
        # The order number is the first 10 hex digits of the UUID.
        digits = search.lower()
        prefix = digits if len(digits) <= 8 else f"{digits[:8]}-{digits[8:]}"
        condition |= Q(id__startswith=prefix)
    return condition


class OrderPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


@extend_schema(
    methods=["GET"],
    parameters=[OpenApiParameter("search", str, description="Email, name or phone")],
    responses=CustomerSerializer(many=True),
    summary="List customers (first 100)",
)
@extend_schema(
    methods=["POST"],
    request=CustomerSerializer,
    responses={201: CustomerSerializer, **errors(400, 403, 409)},
    summary="Add a customer",
)
@api_view(["GET", "POST"])
@permission_classes([TenantMember, allows(Capability.MANAGE_CUSTOMERS)])
def customers(request):
    tenant = current_tenant(request)
    if request.method == "GET":
        queryset = Customer.objects.for_tenant(tenant)
        search = request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(phone__icontains=search)
            )
        queryset = queryset.order_by("last_name", "first_name", "email")[:100]
        return Response(CustomerSerializer(queryset, many=True).data)
    serializer = CustomerSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        customer = serializer.save(organization=tenant.organization)
    except IntegrityError:
        return Response({"email": "A customer with this email already exists."}, status=409)
    return Response(CustomerSerializer(customer).data, status=status.HTTP_201_CREATED)


@extend_schema(
    request=CustomerSerializer,
    responses={200: CustomerSerializer, **errors(400, 403, 404, 409)},
    summary="Get or update a customer",
)
@api_view(["GET", "PATCH"])
@permission_classes([TenantMember, allows(Capability.MANAGE_CUSTOMERS)])
def customer_detail(request, customer_id):
    tenant = current_tenant(request)
    customer = Customer.objects.for_tenant(tenant).filter(id=customer_id).first()
    if customer is None:
        return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
    if request.method == "GET":
        return Response(CustomerSerializer(customer).data)
    serializer = CustomerSerializer(customer, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        customer = serializer.save()
    except IntegrityError:
        return Response({"email": "A customer with this email already exists."}, status=409)
    return Response(CustomerSerializer(customer).data)


@extend_schema(
    methods=["GET"],
    responses={200: CustomerAddressSerializer(many=True), **errors(404)},
    summary="List a customer's addresses",
)
@extend_schema(
    methods=["POST"],
    request=CustomerAddressSerializer,
    responses={201: CustomerAddressSerializer, **errors(400, 403, 404, 409)},
    summary="Add an address",
)
@api_view(["GET", "POST"])
@permission_classes([TenantMember, allows(Capability.MANAGE_CUSTOMERS)])
def customer_addresses(request, customer_id):
    tenant = current_tenant(request)
    customer = Customer.objects.for_tenant(tenant).filter(id=customer_id).first()
    if customer is None:
        return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
    addresses = CustomerAddress.objects.filter(customer=customer).order_by(
        "address_type", "-is_default", "city", "line1"
    )
    if request.method == "GET":
        return Response(CustomerAddressSerializer(addresses, many=True).data)
    serializer = CustomerAddressSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            Customer.objects.select_for_update().get(pk=customer.pk)
            data = serializer.validated_data
            if data.get("is_default", False):
                CustomerAddress.objects.filter(
                    customer=customer,
                    address_type=data["address_type"],
                    is_default=True,
                ).update(is_default=False)
            address = serializer.save(customer=customer)
    except IntegrityError:
        return Response({"detail": "Could not save this customer address."}, status=409)
    return Response(CustomerAddressSerializer(address).data, status=status.HTTP_201_CREATED)


@extend_schema(
    methods=["GET", "PATCH"],
    request=CustomerAddressSerializer,
    responses={200: CustomerAddressSerializer, **errors(400, 403, 404, 409)},
    summary="Get or update an address",
)
@extend_schema(
    methods=["DELETE"], responses={204: None, **errors(403, 404)}, summary="Delete an address"
)
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([TenantMember, allows(Capability.MANAGE_CUSTOMERS)])
def customer_address_detail(request, customer_id, address_id):
    tenant = current_tenant(request)
    address = CustomerAddress.objects.filter(
        id=address_id,
        customer_id=customer_id,
        customer__organization=tenant.organization,
    ).first()
    if address is None:
        return Response({"detail": "Customer address not found."}, status=404)
    if request.method == "GET":
        return Response(CustomerAddressSerializer(address).data)
    if request.method == "DELETE":
        with transaction.atomic():
            Customer.objects.select_for_update().get(pk=address.customer_id)
            CustomerAddress.objects.select_for_update().filter(pk=address.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = CustomerAddressSerializer(address, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        with transaction.atomic():
            Customer.objects.select_for_update().get(pk=address.customer_id)
            address = CustomerAddress.objects.select_for_update().get(pk=address.pk)
            data = serializer.validated_data
            address_type = data.get("address_type", address.address_type)
            is_default = data.get("is_default", address.is_default)
            if is_default:
                CustomerAddress.objects.filter(
                    customer_id=address.customer_id,
                    address_type=address_type,
                    is_default=True,
                ).exclude(pk=address.pk).update(is_default=False)
            address = serializer.save()
    except IntegrityError:
        return Response({"detail": "Could not save this customer address."}, status=409)
    return Response(CustomerAddressSerializer(address).data)


@extend_schema(
    methods=["GET"],
    parameters=[
        OpenApiParameter("store_id", str),
        OpenApiParameter("customer_id", str),
        OpenApiParameter("status", str, enum=Order.Status.values),
        OpenApiParameter("payment_status", str, enum=Order.PaymentStatus.values),
        OpenApiParameter("source", str, enum=Order.Source.values),
        OpenApiParameter("search", str, description="Order number, customer email or name"),
        OpenApiParameter("ordering", str, enum=["created_at", "-created_at"]),
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="Up to 100"),
    ],
    responses={200: paginated("PaginatedOrderList", OrderSerializer), **errors(400)},
    summary="List orders",
    operation_id="orders_list",
)
@extend_schema(
    methods=["POST"],
    request=OrderCreateSerializer,
    responses={201: OrderSerializer, **errors(400, 403, 409)},
    summary="Create a draft order",
)
@api_view(["GET", "POST"])
@permission_classes([TenantMember, allows(Capability.MANAGE_ORDERS)])
def orders(request):
    tenant = current_tenant(request)
    queryset = (
        Order.objects.for_tenant(tenant)
        .select_related("store", "customer", "invoice")
        .prefetch_related(
            "items",
            "status_history__changed_by",
            "invoice__corrections",
            "allocations__warehouse",
            "allocations__variant",
        )
    )
    if request.method == "GET":
        params = request.query_params
        store_id = params.get("store_id")
        if store_id:
            try:
                store_id = UUID(store_id)
            except ValueError:
                return Response({"store_id": "Provide a valid store ID."}, status=400)
            queryset = queryset.filter(store_id=store_id)
        customer_id = params.get("customer_id")
        if customer_id:
            try:
                queryset = queryset.filter(customer_id=UUID(customer_id))
            except ValueError:
                return Response({"customer_id": "Provide a valid customer ID."}, status=400)
        for field, choices in (
            ("status", Order.Status.values),
            ("payment_status", Order.PaymentStatus.values),
            ("source", Order.Source.values),
        ):
            value = params.get(field)
            if value:
                if value not in choices:
                    return Response({field: "Choose a valid value."}, status=400)
                queryset = queryset.filter(**{field: value})
        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(order_search(search))
        ordering = params.get("ordering", "-created_at")
        if ordering not in {"created_at", "-created_at"}:
            return Response({"ordering": "Use created_at or -created_at."}, status=400)
        paginator = OrderPagination()
        page = paginator.paginate_queryset(queryset.order_by(ordering, "id"), request)
        return paginator.get_paginated_response(OrderSerializer(page, many=True).data)
    serializer = OrderCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    store = (
        Store.objects.for_tenant(tenant)
        .filter(id=data["store_id"], status=Store.Status.ACTIVE)
        .first()
    )
    if store is None:
        return Response(
            {"store_id": "An active store in this organization is required."}, status=400
        )

    try:
        with transaction.atomic():
            customer_data = data["customer"]
            customer, _ = Customer.objects.get_or_create(
                organization=tenant.organization,
                email=customer_data["email"],
                defaults={
                    key: customer_data.get(key, "") for key in ("first_name", "last_name", "phone")
                },
            )
            customer = Customer.objects.select_for_update().get(pk=customer.pk)
            snapshot_fields = (
                "first_name",
                "last_name",
                "company",
                "line1",
                "line2",
                "city",
                "region",
                "postal_code",
                "country_code",
                "phone",
            )

            def address_snapshot(address_type, requested_id=None):
                address_query = CustomerAddress.objects.filter(
                    customer=customer,
                    address_type=address_type,
                )
                if requested_id:
                    address = address_query.filter(id=requested_id).first()
                    if address is None:
                        raise ValueError(
                            f"Selected {address_type} address does not belong to this customer."
                        )
                else:
                    address = address_query.filter(is_default=True).first()
                if address is None:
                    return {}
                return {
                    "source_address_id": str(address.id),
                    **{field: getattr(address, field) for field in snapshot_fields},
                }

            order = Order.objects.create(
                organization=tenant.organization,
                store=store,
                customer=customer,
                shipping_address=address_snapshot(
                    CustomerAddress.Type.SHIPPING, data.get("shipping_address_id")
                ),
                billing_address=address_snapshot(
                    CustomerAddress.Type.BILLING, data.get("billing_address_id")
                ),
                currency=store.default_currency,
            )
            order_items = []
            settings_row = checkout_settings(store)
            for line in data["items"]:
                variant = (
                    ProductVariant.objects.select_related("product")
                    .filter(
                        id=line["variant_id"],
                        organization=tenant.organization,
                        product__store=store,
                        product__status="active",
                        status=ProductVariant.Status.ACTIVE,
                    )
                    .first()
                )
                if variant is None:
                    raise ValueError("Every item must be an active variant in the selected store.")
                price = (
                    Price.objects.for_tenant(tenant)
                    .filter(variant=variant, currency=store.default_currency)
                    .first()
                )
                if price is None:
                    raise ValueError(
                        f"Variant {variant.sku} has no price in {store.default_currency}."
                    )
                order_items.append(
                    OrderItem(
                        order=order,
                        variant=variant,
                        product_name=variant.product.name,
                        sku=variant.sku,
                        product_type=variant.product.product_type,
                        quantity=line["quantity"],
                        unit_price=price.amount,
                        tax_rate_percent=product_rate(variant.product, settings_row),
                    )
                )
            OrderItem.objects.bulk_create(order_items)
            # Gross prices include VAT, as at checkout (plan U3.18: reports and invoices).
            order.tax_rate_percent = settings_row.vat_rate_percent
            order.tax_breakdown = tax_breakdown(
                ((item.tax_rate_percent, item.unit_price * item.quantity) for item in order_items),
                shipping_rate=settings_row.vat_rate_percent,
            )
            order.tax_total = total_vat(order.tax_breakdown)
            order.save(update_fields=("tax_rate_percent", "tax_breakdown", "tax_total"))
            # No personal data in events: consumers load the customer by ID when needed.
            record_event(
                event_type="order.created",
                aggregate_type="order",
                aggregate_id=order.id,
                organization_id=order.organization_id,
                store_id=order.store_id,
                payload={
                    "status": order.status,
                    "currency": order.currency,
                    "customer_id": str(customer.id),
                    "items": [
                        {
                            "variant_id": str(item.variant_id),
                            "product_type": item.product_type,
                            "quantity": item.quantity,
                            "unit_price": str(item.unit_price),
                        }
                        for item in order_items
                    ],
                },
            )
    except IntegrityError:
        return Response(
            {"detail": "Could not create the order due to a conflicting record."}, status=409
        )
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=400)
    order = (
        Order.objects.filter(pk=order.pk)
        .select_related("store", "customer", "invoice")
        .prefetch_related(
            "items",
            "status_history__changed_by",
            "invoice__corrections",
            "allocations__warehouse",
            "allocations__variant",
        )
        .get()
    )
    return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


@extend_schema(
    request=inline_serializer(
        name="OrderStatusChange",
        fields={"status": serializers.ChoiceField(choices=Order.Status.choices)},
    ),
    responses={200: OrderSerializer, **errors(400, 403, 404, 409)},
    summary="Get an order or move it to another status",
    description="Confirming reserves stock, cancelling releases it, shipping deducts it.",
)
@api_view(["GET", "PATCH"])
@permission_classes([TenantMember, allows(Capability.MANAGE_ORDERS)])
def order_detail(request, order_id):
    tenant = current_tenant(request)
    if request.method == "GET":
        order = (
            Order.objects.for_tenant(tenant)
            .filter(id=order_id)
            .select_related("store", "customer", "warehouse", "invoice")
            .prefetch_related(
                "items",
                "status_history__changed_by",
                "invoice__corrections",
                "allocations__warehouse",
                "allocations__variant",
            )
            .first()
        )
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(OrderSerializer(order).data)
    new_status = request.data.get("status")
    if new_status not in Order.Status.values:
        return Response({"status": "Choose a valid order status."}, status=400)
    with transaction.atomic():
        order = (
            Order.objects.select_for_update()
            .filter(id=order_id, organization=tenant.organization)
            .first()
        )
        if order is None:
            return Response({"detail": "Order not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            change_status(order, new_status, actor=request.user)
        except OrderRuleError as exc:
            transaction.set_rollback(True)
            return Response({"detail": str(exc)}, status=409)
    order = (
        Order.objects.filter(pk=order.pk)
        .select_related("store", "customer", "invoice")
        .prefetch_related(
            "items",
            "status_history__changed_by",
            "invoice__corrections",
            "allocations__warehouse",
            "allocations__variant",
        )
        .get()
    )
    return Response(OrderSerializer(order).data)
