from django.urls import path

from backend.apps.checkout.api import (
    checkout,
    checkout_discount,
    checkout_options,
    guest_order_detail,
    mark_order_paid,
    retry_order_payment,
    simulate_payment,
)

# Mounted under /api/v1/storefront/
storefront_urlpatterns = [
    path("stores/<uuid:store_id>/checkout/options/", checkout_options, name="checkout-options"),
    path(
        "stores/<uuid:store_id>/checkout/discount/",
        checkout_discount,
        name="checkout-discount",
    ),
    path("stores/<uuid:store_id>/checkout/", checkout, name="checkout"),
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/",
        guest_order_detail,
        name="guest-order-detail",
    ),
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/simulate-payment/",
        simulate_payment,
        name="simulate-payment",
    ),
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/payment/retry/",
        retry_order_payment,
        name="retry-order-payment",
    ),
]

# Mounted under /api/v1/orders/
staff_urlpatterns = [
    path("<uuid:order_id>/mark-paid/", mark_order_paid, name="order-mark-paid"),
]
