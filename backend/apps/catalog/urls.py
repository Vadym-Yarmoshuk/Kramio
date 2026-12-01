from django.urls import path

from backend.apps.catalog.api import product_detail, products
from backend.apps.catalog.bulk_api import bulk_product_prices, bulk_product_status
from backend.apps.catalog.image_api import (
    product_image_content,
    product_image_detail,
    product_images,
)
from backend.apps.catalog.variant_api import (
    product_variant_detail,
    product_variants,
    variant_price_detail,
    variant_prices,
)

urlpatterns = [
    path("", products, name="product-list-create"),
    path("bulk/status/", bulk_product_status, name="product-bulk-status"),
    path("bulk/prices/", bulk_product_prices, name="product-bulk-prices"),
    path("<uuid:product_id>/", product_detail, name="product-detail"),
    path("<uuid:product_id>/variants/", product_variants, name="product-variants"),
    path("variants/<uuid:variant_id>/", product_variant_detail, name="product-variant-detail"),
    path("variants/<uuid:variant_id>/prices/", variant_prices, name="variant-prices"),
    path(
        "variants/<uuid:variant_id>/prices/<uuid:price_id>/",
        variant_price_detail,
        name="variant-price-detail",
    ),
    path("<uuid:product_id>/images/", product_images, name="product-images"),
    path("images/<uuid:image_id>/", product_image_detail, name="product-image-detail"),
    path(
        "images/<uuid:image_id>/content/",
        product_image_content,
        name="product-image-content",
    ),
]
