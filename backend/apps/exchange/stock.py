"""Stock as CSV: one row per SKU and warehouse.

Export columns: `sku`, `product`, `warehouse`, `quantity`, `reserved`. The import reads
`sku`, `warehouse` (name or slug) and `quantity`, the new quantity on hand; other columns
are ignored. Each change is saved as a stock movement with the difference, like a manual
adjustment, so the history shows who changed what.
"""

from __future__ import annotations

from django.utils.text import slugify

from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.exchange.csvio import Report, Table

COLUMNS = ["sku", "product", "warehouse", "quantity", "reserved"]
REQUIRED = ("sku", "warehouse", "quantity")
MAX_QUANTITY = 2_000_000_000


def export_stock(tenant, warehouse=None) -> tuple[list[str], list[list]]:
    items = (
        StockItem.objects.for_tenant(tenant)
        .select_related("warehouse", "variant__product")
        .order_by("warehouse__name", "variant__sku")
    )
    if warehouse is not None:
        items = items.filter(warehouse=warehouse)
    rows = [
        [
            item.variant.sku,
            item.variant.product.name,
            item.warehouse.name,
            item.quantity,
            item.reserved_quantity,
        ]
        for item in items
    ]
    return COLUMNS, rows


def import_stock(tenant, user, table: Table, report: Report, *, reason: str, write: bool) -> None:
    """Check every row and, when `write` is set and nothing is wrong, set the quantities.

    The caller runs this in a transaction and rolls it back for a check-only run or after
    an error, so the import saves all rows or none."""
    warehouses = {item.slug: item for item in Warehouse.objects.for_tenant(tenant)}
    skus = {values["sku"].upper() for _, values in table.rows}
    variants = {
        variant.sku: variant
        for variant in ProductVariant.objects.for_tenant(tenant)
        .filter(sku__in=skus)
        .select_related("product")
    }

    planned: list[tuple[int, ProductVariant, Warehouse, int]] = []
    seen: dict[tuple[str, str], int] = {}
    for row, values in table.rows:
        sku = values["sku"].upper()
        variant = variants.get(sku)
        if variant is None:
            report.error(row, "sku", "No variant has this SKU." if sku else "The SKU is empty.")
            continue
        if variant.product.product_type == Product.Type.DIGITAL:
            report.error(row, "sku", "Digital products have no stock.")
            continue
        warehouse = warehouses.get(slugify(values["warehouse"]))
        if warehouse is None:
            report.error(row, "warehouse", "No warehouse has this name.")
            continue
        key = (variant.sku, warehouse.slug)
        if key in seen:
            report.error(row, "sku", f"This SKU and warehouse are also in row {seen[key]}.")
            continue
        seen[key] = row
        text = values["quantity"].replace(" ", "")
        if not text.isdigit() or int(text) > MAX_QUANTITY:
            report.error(row, "quantity", "Write the quantity as a whole number from 0.")
            continue
        planned.append((row, variant, warehouse, int(text)))
    if report.error_count:
        return

    # Lock the rows in a fixed order, so two imports cannot block each other.
    planned.sort(key=lambda item: (str(item[2].id), str(item[1].id)))
    for row, variant, warehouse, quantity in planned:
        item, _ = StockItem.objects.select_for_update().get_or_create(
            organization_id=tenant.organization_id, warehouse=warehouse, variant=variant
        )
        if quantity < item.reserved_quantity:
            report.error(
                row,
                "quantity",
                f"Orders hold {item.reserved_quantity} of this SKU here; set at least that.",
            )
            continue
        delta = quantity - item.quantity
        if delta == 0:
            report.count("rows_unchanged")
            continue
        report.count("items_changed")
        if not write:
            continue
        item.quantity = quantity
        item.save(update_fields=("quantity",))
        StockMovement.objects.create(
            organization_id=tenant.organization_id,
            stock_item=item,
            delta=delta,
            reason=reason,
            created_by=user,
        )
