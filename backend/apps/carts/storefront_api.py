from decimal import Decimal

from django.db.models import Prefetch
from django.http import HttpResponseNotModified, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from backend.apps.carts.schemas import (
    StorefrontProductPageSerializer,
    StorefrontProductSerializer,
    StorefrontStoreSerializer,
)
from backend.apps.catalog.availability import is_available, variants_in_stock
from backend.apps.catalog.media import STORAGE_ERRORS, image_response, stream_object
from backend.apps.catalog.models import Price, Product, ProductImage, ProductVariant
from backend.apps.openapi import errors
from backend.apps.security.storefront import storefront_api
from backend.apps.stores.models import Store
from backend.apps.stores.serializers import store_logo_url

# Short public cache: an archived product's images stop being served within minutes.
PUBLIC_IMAGE_CACHE_CONTROL = "public, max-age=300"


def _active_store(store_id):
    return (
        Store.objects.select_related("organization")
        .filter(id=store_id, status=Store.Status.ACTIVE, organization__status="active")
        .first()
    )


def storefront_image_url(store_id, image_id):
    return f"/api/v1/storefront/stores/{store_id}/images/{image_id}/"


def _storefront_products(store):
    prices = Price.objects.filter(
        organization=store.organization,
        currency=store.default_currency,
    )
    variants = (
        ProductVariant.objects.filter(
            organization=store.organization,
            status=ProductVariant.Status.ACTIVE,
        )
        .prefetch_related(Prefetch("prices", queryset=prices, to_attr="storefront_prices"))
        .order_by("sku")
    )
    images = ProductImage.objects.order_by("position", "created_at")
    return Product.objects.filter(
        organization=store.organization,
        store=store,
        status=Product.Status.ACTIVE,
    ).prefetch_related(
        Prefetch("variants", queryset=variants, to_attr="storefront_variants"),
        Prefetch("images", queryset=images, to_attr="storefront_images"),
    )


def _stock_for(store, products):
    return variants_in_stock(
        store.organization_id,
        (variant.id for product in products for variant in product.storefront_variants),
    )


def _product_data(product, store, in_stock_ids):
    variants = []
    for variant in product.storefront_variants:
        price = next(iter(variant.storefront_prices), None)
        if price is None:
            continue
        variants.append(
            {
                "id": str(variant.id),
                "sku": variant.sku,
                "attributes": variant.attributes,
                "price": str(price.amount.quantize(Decimal("0.01"))),
                "currency": price.currency,
                "available": is_available(product.product_type, variant.id, in_stock_ids),
            }
        )
    return {
        "id": str(product.id),
        "slug": product.slug,
        "name": product.name,
        "description": product.description,
        "product_type": product.product_type,
        "currency": store.default_currency,
        "available": any(variant["available"] for variant in variants),
        "images": [
            {
                "id": str(image.id),
                "url": storefront_image_url(store.id, image.id),
                "alt_text": image.alt_text or product.name,
                "width": image.width,
                "height": image.height,
            }
            for image in product.storefront_images
        ],
        "variants": variants,
    }


@extend_schema(
    parameters=[
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="1–100, default 20"),
    ],
    responses={200: StorefrontProductPageSerializer, **errors(400, 404)},
    summary="Public products of an active store",
    operation_id="storefront_products_list",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_products(request, store_id):
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    try:
        page = int(request.GET.get("page", "1"))
        page_size = int(request.GET.get("page_size", "20"))
    except ValueError:
        return JsonResponse({"detail": "Page and page_size must be integers."}, status=400)
    if page < 1 or not 1 <= page_size <= 100:
        return JsonResponse({"detail": "Invalid page or page_size."}, status=400)

    products = _storefront_products(store).order_by("name", "id")
    count = products.count()
    start = (page - 1) * page_size
    page_products = list(products[start : start + page_size])
    in_stock_ids = _stock_for(store, page_products)
    results = [_product_data(product, store, in_stock_ids) for product in page_products]
    return JsonResponse(
        {
            "count": count,
            "page": page,
            "page_size": page_size,
            "results": results,
        }
    )


@extend_schema(
    responses={200: StorefrontProductSerializer, **errors(404)},
    summary="Public product by slug",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_product_detail(request, store_id, product_slug):
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    product = _storefront_products(store).filter(slug=product_slug).first()
    if product is None:
        return JsonResponse({"detail": "Product not found."}, status=404)
    return JsonResponse(_product_data(product, store, _stock_for(store, [product])))


@extend_schema(
    responses={
        (200, "image/*"): OpenApiResponse(OpenApiTypes.BINARY, description="The image"),
        304: None,
        **errors(404),
    },
    summary="Public product image (short cache with ETag)",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_image(request, store_id, image_id):
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    image = ProductImage.objects.filter(
        id=image_id,
        organization_id=store.organization_id,
        product__store=store,
        product__status=Product.Status.ACTIVE,
    ).first()
    if image is None:
        return JsonResponse({"detail": "Image not found."}, status=404)

    # Stored objects are never overwritten, so the image ID identifies the content.
    etag = f'"{image.id.hex}"'
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
    else:
        try:
            response = image_response(image, cache_control=PUBLIC_IMAGE_CACHE_CONTROL)
        except STORAGE_ERRORS:
            return JsonResponse({"detail": "The image is temporarily unavailable."}, status=503)
        response["Content-Disposition"] = "inline"
    response["ETag"] = etag
    response["Cache-Control"] = PUBLIC_IMAGE_CACHE_CONTROL
    return response


@extend_schema(
    responses={200: StorefrontStoreSerializer, **errors(404)},
    summary="Public facts about an active store",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_store(request, store_id):
    """Public facts about an active store, for the storefront header."""
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    return JsonResponse(
        {
            "id": str(store.id),
            "name": store.name,
            "currency": store.default_currency,
            "locale": store.default_locale,
            "tagline": store.tagline,
            "primary_color": store.primary_color or None,
            "logo_url": store_logo_url(store),
        }
    )


@extend_schema(
    responses={
        (200, "image/*"): OpenApiResponse(OpenApiTypes.BINARY, description="The image"),
        304: None,
        **errors(404),
    },
    summary="Public store logo (long cache, versioned URL)",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_logo(request, store_id):
    store = _active_store(store_id)
    if store is None or not store.logo_storage_key:
        return JsonResponse({"detail": "Logo not found."}, status=404)
    # The URL carries ?v=<timestamp>, so a new logo gets a new URL and can be cached long.
    etag = f'"{store.logo_storage_key.rsplit("/", 1)[-1]}"'
    cache_control = "public, max-age=86400"
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
    else:
        try:
            response = stream_object(
                storage_key=store.logo_storage_key,
                content_type=store.logo_content_type,
                size_bytes=store.logo_size_bytes,
                cache_control=cache_control,
            )
        except STORAGE_ERRORS:
            return JsonResponse({"detail": "The logo is temporarily unavailable."}, status=503)
        response["Content-Disposition"] = "inline"
    response["ETag"] = etag
    response["Cache-Control"] = cache_control
    return response
