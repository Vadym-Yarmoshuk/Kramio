from django.urls import path

from backend.apps.orders.api import (
    customer_address_detail,
    customer_addresses,
    customer_detail,
    customers,
    order_detail,
    orders,
)
from backend.apps.orders.stats import order_stats

urlpatterns = [
    path("customers/", customers, name="customer-list-create"),
    path(
        "customers/<uuid:customer_id>/addresses/",
        customer_addresses,
        name="customer-address-list-create",
    ),
    path(
        "customers/<uuid:customer_id>/addresses/<uuid:address_id>/",
        customer_address_detail,
        name="customer-address-detail",
    ),
    path("customers/<uuid:customer_id>/", customer_detail, name="customer-detail"),
    path("stats/", order_stats, name="order-stats"),
    path("", orders, name="order-list-create"),
    path("<uuid:order_id>/", order_detail, name="order-detail"),
]
