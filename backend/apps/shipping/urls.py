from django.urls import path

from backend.apps.shipping.api import (
    carrier_webhook,
    carriers,
    order_shipment_options,
    order_shipments,
    pickup_points,
    shipment_label,
    shipment_refresh,
    shipment_status,
)

# Mounted under /api/v1/shipping/
urlpatterns = [
    path("carriers/", carriers, name="shipping-carriers"),
    path("shipments/<uuid:shipment_id>/label/", shipment_label, name="shipment-label"),
    path("shipments/<uuid:shipment_id>/refresh/", shipment_refresh, name="shipment-refresh"),
    path("shipments/<uuid:shipment_id>/status/", shipment_status, name="shipment-status"),
    # Public: carriers call it; the adapter verifies each request.
    path("webhooks/<slug:carrier_code>/", carrier_webhook, name="shipping-webhook"),
]

# Mounted under /api/v1/orders/
order_urlpatterns = [
    path("<uuid:order_id>/shipments/", order_shipments, name="order-shipments"),
    path(
        "<uuid:order_id>/shipments/options/",
        order_shipment_options,
        name="order-shipment-options",
    ),
]

# Mounted under /api/v1/storefront/
storefront_urlpatterns = [
    path("stores/<uuid:store_id>/pickup-points/", pickup_points, name="pickup-points"),
]
