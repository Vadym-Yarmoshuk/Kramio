from django.urls import path

from backend.apps.digital.api import (
    digital_asset_detail,
    digital_asset_file,
    digital_delivery_detail,
    guest_download_link,
    guest_order_downloads,
    order_digital_deliveries,
    product_digital_assets,
    signed_download,
)

# Mounted under /api/v1/products/
product_urlpatterns = [
    path(
        "<uuid:product_id>/digital-assets/",
        product_digital_assets,
        name="product-digital-assets",
    ),
    path("digital-assets/<uuid:asset_id>/", digital_asset_detail, name="digital-asset-detail"),
    path("digital-assets/<uuid:asset_id>/file/", digital_asset_file, name="digital-asset-file"),
]

# Mounted under /api/v1/orders/
order_urlpatterns = [
    path(
        "<uuid:order_id>/digital-deliveries/",
        order_digital_deliveries,
        name="order-digital-deliveries",
    ),
    path(
        "digital-deliveries/<uuid:delivery_id>/",
        digital_delivery_detail,
        name="digital-delivery-detail",
    ),
]

# Mounted under /api/v1/storefront/
storefront_urlpatterns = [
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/downloads/",
        guest_order_downloads,
        name="guest-order-downloads",
    ),
    path(
        "stores/<uuid:store_id>/orders/<uuid:order_id>/downloads/<uuid:delivery_id>/link/",
        guest_download_link,
        name="guest-download-link",
    ),
    path("downloads/<str:token>/", signed_download, name="signed-download"),
]
