"""OpenAPI shapes of the public storefront and guest cart responses.

The views build these dictionaries directly (see storefront_api.py and api.py); these
serializers document them for /api/schema/ and the generated frontend types.
"""

from typing import Any

from rest_framework import serializers

from backend.apps.catalog.models import Product


def money(**kwargs: Any) -> serializers.DecimalField:
    """An amount as a decimal string, like every amount in the API."""
    return serializers.DecimalField(max_digits=14, decimal_places=2, **kwargs)


class StorefrontStoreSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    currency = serializers.CharField()
    locale = serializers.CharField()
    tagline = serializers.CharField()
    primary_color = serializers.CharField(allow_null=True)
    logo_url = serializers.CharField(allow_null=True)


class StorefrontImageSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    url = serializers.CharField()
    alt_text = serializers.CharField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()


class StorefrontVariantSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    sku = serializers.CharField()
    attributes = serializers.DictField(child=serializers.CharField())
    price = money()
    currency = serializers.CharField()
    available = serializers.BooleanField()


class StorefrontAttributeSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    value = serializers.CharField()


class StorefrontOptionSerializer(serializers.Serializer):
    """A variant attribute to pick on the product page, with its values in order."""

    code = serializers.CharField()
    name = serializers.CharField()
    values = serializers.ListField(child=serializers.CharField())


class StorefrontFacetValueSerializer(serializers.Serializer):
    value = serializers.CharField()
    count = serializers.IntegerField(help_text="Products with this value among the matches.")


class StorefrontFacetSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Filter with attr.<code>=<value> (repeat for more).")
    name = serializers.CharField()
    values = StorefrontFacetValueSerializer(many=True)


class StorefrontRatingSerializer(serializers.Serializer):
    average = serializers.DecimalField(
        max_digits=2, decimal_places=1, allow_null=True, help_text="Null without reviews"
    )
    count = serializers.IntegerField(help_text="Published reviews")


class StorefrontProductSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.SlugField()
    name = serializers.CharField()
    description = serializers.CharField()
    product_type = serializers.ChoiceField(choices=Product.Type.choices)
    currency = serializers.CharField()
    available = serializers.BooleanField()
    images = StorefrontImageSerializer(many=True)
    variants = StorefrontVariantSerializer(many=True)
    attributes = StorefrontAttributeSerializer(
        many=True, help_text="Product-level attributes (for example the brand)."
    )
    options = StorefrontOptionSerializer(
        many=True, help_text="Variant attributes to pick (empty in lists)."
    )
    rating = StorefrontRatingSerializer()


class StorefrontCategorySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.CharField()
    parent_id = serializers.UUIDField(allow_null=True)
    product_count = serializers.IntegerField(help_text="Active products, subcategories included")


class StorefrontProductPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    results = StorefrontProductSerializer(many=True)
    facets = StorefrontFacetSerializer(
        many=True,
        help_text="Filterable attributes of the products matching the search and category.",
    )


class CartLineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    variant_id = serializers.UUIDField()
    product_name = serializers.CharField()
    sku = serializers.CharField()
    quantity = serializers.IntegerField()
    unit_price = money(allow_null=True)
    line_total = money(allow_null=True)
    currency = serializers.CharField()
    available = serializers.BooleanField(help_text="False when archived or sold out since added.")
    image_url = serializers.CharField(allow_null=True)


class CartSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    store_id = serializers.UUIDField()
    currency = serializers.CharField()
    items = CartLineSerializer(many=True)
    subtotal = money(allow_null=True, help_text="Null while an item has no price.")
    expires_at = serializers.DateTimeField()


class CartItemAddSerializer(serializers.Serializer):
    variant_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, default=1)


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)
