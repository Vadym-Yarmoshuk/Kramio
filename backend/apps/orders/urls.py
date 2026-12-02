from django.urls import path

from backend.apps.orders.api import (
    customer_address_detail,
    customer_addresses,
    customer_detail,
    customers,
    order_detail,
    orders,
)
from backend.apps.orders.bulk_api import bulk_order_status
from backend.apps.orders.settings_api import order_settings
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
    path("settings/", order_settings, name="order-settings"),
    path("bulk/status/", bulk_order_status, name="order-bulk-status"),
    path("", orders, name="order-list-create"),
    path("<uuid:order_id>/", order_detail, name="order-detail"),
]
