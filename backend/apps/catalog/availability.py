from django.db.models import F, Sum

from backend.apps.catalog.inventory_models import StockItem
from backend.apps.catalog.models import Product


def stocked_variant_ids(organization_id):
    """A query of the variant IDs with unreserved stock in any organization warehouse."""
    return (
        StockItem.objects.filter(
            organization_id=organization_id,
            warehouse__organization_id=organization_id,
            warehouse__sellable=True,
        )
        .values("variant_id")
        .annotate(free=Sum(F("quantity") - F("reserved_quantity")))
        .filter(free__gt=0)
        .values_list("variant_id", flat=True)
    )


def variants_in_stock(organization_id, variant_ids):
    """Return the IDs of variants with unreserved stock in any organization warehouse.

    Public callers get only this yes/no signal; exact quantities stay internal.
    """
    variant_ids = list(variant_ids)
    if not variant_ids:
        return set()
    return set(stocked_variant_ids(organization_id).filter(variant_id__in=variant_ids))


def is_available(product_type, variant_id, in_stock_ids):
    """Digital products never depend on warehouse stock."""
    return product_type == Product.Type.DIGITAL or variant_id in in_stock_ids
