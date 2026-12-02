from django.urls import path

from backend.apps.carts.api import cart_detail, cart_item_detail, cart_items
from backend.apps.carts.storefront_api import (
    storefront_categories,
    storefront_image,
    storefront_logo,
    storefront_product_detail,
    storefront_products,
    storefront_store,
)
from backend.apps.reviews.storefront_api import product_reviews

urlpatterns = [
    path("stores/<uuid:store_id>/", storefront_store, name="storefront-store"),
    path("stores/<uuid:store_id>/logo/", storefront_logo, name="storefront-logo"),
    path(
        "stores/<uuid:store_id>/images/<uuid:image_id>/",
        storefront_image,
        name="storefront-image",
    ),
    path("stores/<uuid:store_id>/products/", storefront_products, name="storefront-products"),
    path(
        "stores/<uuid:store_id>/categories/",
        storefront_categories,
        name="storefront-categories",
    ),
    path(
        "stores/<uuid:store_id>/products/<slug:product_slug>/",
        storefront_product_detail,
        name="storefront-product-detail",
    ),
    path(
        "stores/<uuid:store_id>/products/<uuid:product_id>/reviews/",
        product_reviews,
        name="storefront-product-reviews",
    ),
    path("stores/<uuid:store_id>/cart/", cart_detail, name="storefront-cart"),
    path("stores/<uuid:store_id>/cart/items/", cart_items, name="storefront-cart-items"),
    path(
        "stores/<uuid:store_id>/cart/items/<uuid:item_id>/",
        cart_item_detail,
        name="storefront-cart-item-detail",
    ),
]
