"""Global search of the merchant panel, for the Ctrl+K window (plan U3.15)."""

from django.db.models import F, Q, Value
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.apps.catalog.models import Product
from backend.apps.catalog.search import normalized, search_products
from backend.apps.openapi import errors
from backend.apps.orders.api import order_search
from backend.apps.orders.models import Customer, Order
from backend.apps.tenancy.context import current_tenant
from backend.apps.tenancy.permissions import tenant_permissions

LIMIT = 5
MAX_QUERY_LENGTH = 100


class OrderHitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.CharField()
    customer = serializers.CharField()
    status = serializers.ChoiceField(choices=Order.Status.choices)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()


class ProductHitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    store = serializers.CharField()
    status = serializers.ChoiceField(choices=Product.Status.choices)


class CustomerHitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    email = serializers.EmailField()


class SearchResultsSerializer(serializers.Serializer):
    orders = OrderHitSerializer(many=True)
    products = ProductHitSerializer(many=True)
    customers = CustomerHitSerializer(many=True)


def _name(person) -> str:
    return " ".join(part for part in (person.first_name, person.last_name) if part)


@extend_schema(
    parameters=[OpenApiParameter("q", str, description="Text to look for (2–100 characters)")],
    responses={200: SearchResultsSerializer, **errors(400)},
    summary="Search orders, products and customers of the organization (5 of each)",
)
@api_view(["GET"])
@permission_classes(tenant_permissions())
def global_search(request):
    tenant = current_tenant(request)
    query = " ".join(request.query_params.get("q", "").split())[:MAX_QUERY_LENGTH]
    if len(query) < 2:
        return Response({"orders": [], "products": [], "customers": []})

    orders = (
        Order.objects.for_tenant(tenant)
        .select_related("customer")
        .prefetch_related("items")  # the total is the sum of the items
        .filter(order_search(query))
        .order_by("-created_at", "id")[:LIMIT]
    )
    products = (
        search_products(Product.objects.for_tenant(tenant).select_related("store"), query)
        .exclude(status=Product.Status.ARCHIVED)
        .order_by("-search_rank", "name", "id")[:LIMIT]
    )
    customers = (
        Customer.objects.for_tenant(tenant)
        .annotate(
            # Names without Polish letters or case ("lukasz" finds "Łukasz").
            search_term=normalized(Value(query)),
            search_first=normalized(F("first_name")),
            search_last=normalized(F("last_name")),
        )
        .filter(
            Q(email__icontains=query)
            | Q(phone__icontains=query)
            | Q(search_first__contains=F("search_term"))
            | Q(search_last__contains=F("search_term"))
        )
        .order_by("last_name", "first_name", "email")[:LIMIT]
    )
    results = {
        "orders": [
            {
                "id": order.id,
                "number": order.number,
                "customer": _name(order.customer) or order.customer.email,
                "status": order.status,
                "total": order.grand_total,
                "currency": order.currency,
            }
            for order in orders
        ],
        "products": [
            {
                "id": product.id,
                "name": product.name,
                "store": product.store.name,
                "status": product.status,
            }
            for product in products
        ],
        "customers": [
            {"id": customer.id, "name": _name(customer), "email": customer.email}
            for customer in customers
        ],
    }
    # Through the serializer: amounts as strings, like every other endpoint.
    return Response(SearchResultsSerializer(results).data)
