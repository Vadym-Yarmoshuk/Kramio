"""Product attributes: allowed values, storefront filters and the product page's pickers.

Values are stored on products and variants as `attributes` = {code: value}. A key that
matches a defined attribute of the store must hold one of its values (the case is taken
from the definition); other keys stay free text and are only shown, never filtered.
"""

from __future__ import annotations

from collections import defaultdict

from django.db import transaction
from django.db.models import QuerySet

from backend.apps.catalog import cache as catalog_cache
from backend.apps.catalog.models import Attribute, AttributeValue, Product, ProductVariant

MAX_VALUES = 100


class AttributeError_(Exception):
    """An attribute or value cannot be saved; the message is for the merchant."""


def defined(store) -> dict[str, Attribute]:
    """The store's attributes by code, with their values in order."""
    return {
        attribute.code: attribute
        for attribute in Attribute.objects.filter(store=store).prefetch_related("values")
    }


def clean_attributes(store, level: str, data: dict, *, attributes=None) -> dict:
    """Check attribute values of a product (level "product") or variant ("variant").
    Empty values are dropped. Raises AttributeError_ with a readable message."""
    attributes = defined(store) if attributes is None else attributes
    cleaned: dict[str, str] = {}
    for raw_key, raw_value in data.items():
        key, value = str(raw_key).strip(), str(raw_value).strip()
        if not key:
            raise AttributeError_("An attribute name is empty.")
        if not value:
            continue
        attribute = attributes.get(key)
        if attribute is None:
            cleaned[key] = value[:255]
            continue
        if attribute.level != level:
            raise AttributeError_(f"{attribute.name} is set on the {attribute.level}, not here.")
        match = next(
            (
                item.value
                for item in attribute.values.all()
                if item.value.casefold() == value.casefold()
            ),
            None,
        )
        if match is None:
            allowed = ", ".join(item.value for item in attribute.values.all())
            raise AttributeError_(f"{attribute.name}: choose one of {allowed}.")
        cleaned[key] = match
    return cleaned


def _holders(attribute: Attribute) -> QuerySet:
    """Products or variants of the store that can hold this attribute."""
    if attribute.level == Attribute.Level.PRODUCT:
        return Product.objects.filter(store=attribute.store_id)
    return ProductVariant.objects.filter(product__store=attribute.store_id)


def usage(attribute: Attribute, value: str) -> int:
    return _holders(attribute).filter(**{f"attributes__{attribute.code}": value}).count()


def _rename(attribute: Attribute, old: str, new: str) -> None:
    for holder in _holders(attribute).filter(**{f"attributes__{attribute.code}": old}):
        holder.attributes = {**holder.attributes, attribute.code: new}
        holder.save(update_fields=("attributes", "updated_at"))


def save_values(attribute: Attribute, values: list[dict]) -> None:
    """Replace the attribute's values with `values` ([{"id"?, "value"}], in order). A
    changed value is renamed on every product or variant; a value in use cannot go."""
    if len(values) > MAX_VALUES:
        raise AttributeError_(f"An attribute can have at most {MAX_VALUES} values.")
    texts = [str(item.get("value", "")).strip()[:100] for item in values]
    if any(not text for text in texts):
        raise AttributeError_("A value is empty.")
    if len({text.casefold() for text in texts}) != len(texts):
        raise AttributeError_("Each value can be in the list once.")
    with transaction.atomic():
        current = {str(item.id): item.value for item in attribute.values.select_for_update()}
        ids = [str(item.get("id") or "") for item in values]
        if any(value_id and value_id not in current for value_id in ids):
            raise AttributeError_("A value does not belong to this attribute.")
        for value_id, text in current.items():
            if value_id not in ids and (used := usage(attribute, text)):
                raise AttributeError_(
                    f"{text} is used by {used} products or variants. "
                    "Change them first, or rename the value."
                )
        AttributeValue.objects.filter(attribute=attribute).exclude(
            id__in=[i for i in ids if i]
        ).delete()
        renames = {
            value_id: (current[value_id], text)
            for value_id, text in zip(ids, texts, strict=True)
            if value_id and current[value_id] != text
        }
        # Two phases through placeholders, so swapped or chained names (S<->M) stay right.
        for value_id, (old, _new) in renames.items():
            _rename(attribute, old, f"__renaming__{value_id}")
            AttributeValue.objects.filter(pk=value_id).update(value=f"__renaming__{value_id}")
        for value_id, (_old, new) in renames.items():
            _rename(attribute, f"__renaming__{value_id}", new)
        for position, (value_id, text) in enumerate(zip(ids, texts, strict=True)):
            if value_id:
                AttributeValue.objects.filter(pk=value_id).update(value=text, position=position)
            else:
                AttributeValue.objects.create(attribute=attribute, value=text, position=position)
        # Renames and new positions above use `update()`, which sends no signals.
        catalog_cache.invalidate(attribute.organization_id)


def filter_products(store, products: QuerySet, selected: dict[str, list[str]]) -> QuerySet:
    """Keep products matching the chosen values: any value of one attribute, every
    attribute. Unknown or non-filterable attributes are ignored."""
    attributes = defined(store)
    for code, values in selected.items():
        attribute = attributes.get(code)
        if attribute is None or not attribute.filterable or not values:
            continue
        lookup = {f"attributes__{attribute.code}__in": values}
        if attribute.level == Attribute.Level.PRODUCT:
            products = products.filter(**lookup)
        else:
            products = products.filter(
                id__in=ProductVariant.objects.filter(
                    status=ProductVariant.Status.ACTIVE, **lookup
                ).values("product_id")
            )
    return products


def facets(store, products: QuerySet) -> list[dict]:
    """Filterable attributes with their values and how many of `products` have each."""
    attributes = [a for a in defined(store).values() if a.filterable]
    if not attributes:
        return []
    product_values: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    ids = list(products.values_list("id", flat=True))
    for product_id, data in Product.objects.filter(id__in=ids).values_list("id", "attributes"):
        for code, value in (data or {}).items():
            product_values[code][value].add(product_id)
    variants = ProductVariant.objects.filter(
        product_id__in=ids, status=ProductVariant.Status.ACTIVE
    ).values_list("product_id", "attributes")
    for product_id, data in variants:
        for code, value in (data or {}).items():
            product_values[code][value].add(product_id)
    result = []
    for attribute in attributes:
        found = product_values.get(attribute.code, {})
        values = [
            {"value": item.value, "count": len(found.get(item.value, ()))}
            for item in attribute.values.all()
            if found.get(item.value)
        ]
        if values:
            result.append({"code": attribute.code, "name": attribute.name, "values": values})
    return result


def product_details(store, product, variants, *, attributes=None) -> tuple[list, list]:
    """(the product's attributes to show, the variant pickers) for the product page."""
    attributes = defined(store) if attributes is None else attributes
    shown = [
        {"code": code, "name": attribute.name, "value": product.attributes[code]}
        for code, attribute in attributes.items()
        if attribute.level == Attribute.Level.PRODUCT and product.attributes.get(code)
    ]
    options = []
    for code, attribute in attributes.items():
        if attribute.level != Attribute.Level.VARIANT:
            continue
        present = {variant.attributes.get(code) for variant in variants}
        values = [item.value for item in attribute.values.all() if item.value in present]
        if values:
            options.append({"code": code, "name": attribute.name, "values": values})
    return shown, options


def selected_from_query(params) -> dict[str, list[str]]:
    """`attr.<code>=<value>` query parameters (repeat for more values)."""
    return {
        key.removeprefix("attr."): [value[:100] for value in params.getlist(key) if value][:20]
        for key in params
        if key.startswith("attr.")
    }
