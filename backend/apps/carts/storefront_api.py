from decimal import Decimal

from django.db.models import F, Min, OuterRef, Prefetch, Subquery
from django.http import HttpResponseNotModified, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from backend.apps.carts.schemas import (
    StorefrontCategorySerializer,
    StorefrontProductPageSerializer,
    StorefrontProductSerializer,
    StorefrontStoreSerializer,
)
from backend.apps.catalog.attributes import (
    defined,
    filter_products,
    product_details,
    selected_from_query,
)
from backend.apps.catalog.attributes import facets as attribute_facets
from backend.apps.catalog.availability import is_available, variants_in_stock
from backend.apps.catalog.cache import cached_json
from backend.apps.catalog.media import (
    STORAGE_ERRORS,
    image_response,
    requested_width,
    stream_object,
)
from backend.apps.catalog.models import Category, Price, Product, ProductImage, ProductVariant
from backend.apps.catalog.renditions import pick
from backend.apps.catalog.search import search_products
from backend.apps.openapi import errors
from backend.apps.reviews.services import summaries as review_summaries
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


def _product_data(product, store, in_stock_ids, *, attributes, with_options=False, rating=None):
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
    shown, options = product_details(
        store, product, product.storefront_variants, attributes=attributes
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
        "attributes": shown,
        "options": options if with_options else [],
        # Plan U3.11: published reviews.
        "rating": rating or {"average": None, "count": 0},
    }


def _category_tree(store):
    """Active categories of the store and, for each ID, the IDs of its subtree."""
    categories = list(
        Category.objects.filter(store=store, status=Category.Status.ACTIVE).order_by("name")
    )
    children: dict = {}
    for category in categories:
        children.setdefault(category.parent_id, []).append(category.id)

    def subtree(category_id, seen=None):
        seen = seen or set()
        if category_id in seen:  # a cycle in bad data must not loop forever
            return set()
        seen.add(category_id)
        ids = {category_id}
        for child in children.get(category_id, []):
            ids |= subtree(child, seen)
        return ids

    return categories, {category.id: subtree(category.id) for category in categories}


MAX_QUERY_LENGTH = 100
# `sort` of the product list; without it: relevance when searching, otherwise the name.
SORTS = ("relevance", "name", "price_asc", "price_desc", "newest")


def _ordered(products, store, sort):
    if sort == "relevance":
        return products.order_by("-search_rank", "name", "id")
    if sort == "newest":
        return products.order_by("-created_at", "id")
    if sort in ("price_asc", "price_desc"):
        # The lowest price of the product's active variants in the store currency.
        lowest = (
            Price.objects.filter(
                organization=store.organization,
                currency=store.default_currency,
                variant__product=OuterRef("pk"),
                variant__status=ProductVariant.Status.ACTIVE,
            )
            .order_by()
            .values("variant__product")
            .annotate(lowest=Min("amount"))
            .values("lowest")
        )
        products = products.annotate(lowest_price=Subquery(lowest))
        price = F("lowest_price")
        order = price.asc(nulls_last=True) if sort == "price_asc" else price.desc(nulls_last=True)
        return products.order_by(order, "name", "id")
    return products.order_by("name", "id")


@extend_schema(
    parameters=[
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="1–100, default 20"),
        OpenApiParameter(
            "q",
            str,
            description="Search in the name and description (typos and Polish letters "
            "tolerated) and the exact SKU",
        ),
        OpenApiParameter(
            "sort",
            str,
            enum=list(SORTS),
            description="relevance (default with q), name (default), price_asc, price_desc, newest",
        ),
        OpenApiParameter("category", str, description="Category slug; subcategories included"),
        OpenApiParameter(
            "attr.<code>",
            str,
            description="Attribute filter, for example attr.size=1 kg (repeat for more values; "
            "values of one attribute: any, different attributes: all)",
        ),
    ],
    responses={200: StorefrontProductPageSerializer, 304: None, **errors(400, 404)},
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
    sort = request.GET.get("sort", "")
    if sort and sort not in SORTS:
        return JsonResponse({"detail": f"sort must be one of: {', '.join(SORTS)}."}, status=400)
    return cached_json(
        request,
        organization_id=store.organization_id,
        scope=f"products:{store.id}",
        build=lambda: (200, _products_page(request, store, page, page_size, sort)),
    )


def _products_page(request, store, page, page_size, sort):
    products = _storefront_products(store)
    query = request.GET.get("q", "").strip()[:MAX_QUERY_LENGTH]
    if query:
        products = search_products(products, query)
    category_slug = request.GET.get("category", "").strip()
    if category_slug:
        categories, subtrees = _category_tree(store)
        selected = next((c for c in categories if c.slug == category_slug), None)
        if selected is None:
            products = products.none()
        else:
            products = products.filter(
                id__in=Product.objects.filter(categories__in=subtrees[selected.id]).values("id")
            )
    # Counts for the filters: the products of this search and category, before the
    # attribute filters, so every value shows how many products it would add.
    facets = attribute_facets(store, products)
    products = filter_products(store, products, selected_from_query(request.GET))
    if not sort or (sort == "relevance" and not query):
        sort = "relevance" if query else "name"
    products = _ordered(products, store, sort)
    count = products.count()
    start = (page - 1) * page_size
    page_products = list(products[start : start + page_size])
    in_stock_ids = _stock_for(store, page_products)
    attributes = defined(store)
    ratings = review_summaries([product.id for product in page_products])
    results = [
        _product_data(
            product,
            store,
            in_stock_ids,
            attributes=attributes,
            rating=ratings[str(product.id)],
        )
        for product in page_products
    ]
    return {
        "count": count,
        "page": page,
        "page_size": page_size,
        "results": results,
        "facets": facets,
    }


@extend_schema(
    responses={200: StorefrontProductSerializer, 304: None, **errors(404)},
    summary="Public product by slug",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_product_detail(request, store_id, product_slug):
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)

    def build():
        product = _storefront_products(store).filter(slug=product_slug).first()
        if product is None:
            return 404, {"detail": "Product not found."}
        stock = _stock_for(store, [product])
        return 200, _product_data(
            product,
            store,
            stock,
            attributes=defined(store),
            with_options=True,
            rating=review_summaries([product.id])[str(product.id)],
        )

    return cached_json(
        request,
        organization_id=store.organization_id,
        scope=f"product:{store.id}:{product_slug}",
        build=build,
    )


@extend_schema(
    parameters=[
        OpenApiParameter(
            "w",
            int,
            description="Wanted width in px: the smallest WebP rendition at least this wide, "
            "or the original",
        )
    ],
    responses={
        (200, "image/*"): OpenApiResponse(OpenApiTypes.BINARY, description="The image"),
        304: None,
        **errors(400, 404),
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
    try:
        width = requested_width(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    rendition = pick(image, width) if width else None

    # Stored objects are never overwritten, so the image ID (and rendition width)
    # identifies the content.
    etag = f'"{image.id.hex}-w{rendition["width"]}"' if rendition else f'"{image.id.hex}"'
    if request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
    else:
        try:
            response = image_response(
                image, cache_control=PUBLIC_IMAGE_CACHE_CONTROL, rendition=rendition
            )
        except STORAGE_ERRORS:
            return JsonResponse({"detail": "The image is temporarily unavailable."}, status=503)
        response["Content-Disposition"] = "inline"
    response["ETag"] = etag
    response["Cache-Control"] = PUBLIC_IMAGE_CACHE_CONTROL
    return response


@extend_schema(
    responses={200: StorefrontCategorySerializer(many=True), 304: None, **errors(404)},
    summary="Active categories of an active store, with product counts",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_categories(request, store_id):
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    return cached_json(
        request,
        organization_id=store.organization_id,
        scope=f"categories:{store.id}",
        build=lambda: (200, _categories(store)),
    )


def _categories(store):
    categories, subtrees = _category_tree(store)
    links = Product.categories.through.objects.filter(
        product__store=store, product__status=Product.Status.ACTIVE
    ).values_list("category_id", "product_id")
    products_by_category: dict = {}
    for category_id, product_id in links:
        products_by_category.setdefault(category_id, set()).add(product_id)
    results = []
    for category in categories:
        products = set().union(*(products_by_category.get(i, set()) for i in subtrees[category.id]))
        results.append(
            {
                "id": str(category.id),
                "name": category.name,
                "slug": category.slug,
                "parent_id": str(category.parent_id) if category.parent_id else None,
                "product_count": len(products),
            }
        )
    return results


@extend_schema(
    responses={200: StorefrontStoreSerializer, 304: None, **errors(404)},
    summary="Public facts about an active store",
    tags=["storefront"],
)
@storefront_api(["GET"])
def storefront_store(request, store_id):
    """Public facts about an active store, for the storefront header."""
    store = _active_store(store_id)
    if store is None:
        return JsonResponse({"detail": "Store not found."}, status=404)
    data = {
        "id": str(store.id),
        "name": store.name,
        "currency": store.default_currency,
        "locale": store.default_locale,
        "tagline": store.tagline,
        "primary_color": store.primary_color or None,
        "logo_url": store_logo_url(store),
    }
    # Already loaded: the cache adds only the ETag (and 304) here.
    return cached_json(
        request,
        organization_id=store.organization_id,
        scope=f"store:{store.id}",
        build=lambda: (200, data),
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
