"""Products as CSV: one row per variant, keyed by the SKU.

Columns: `sku`, `product_slug` (rows with the same slug are one product), `product_name`,
`product_type`, `product_status`, `description`, `vat_rate`, `categories` (category slugs
separated by `|`), `variant_status`, `price.<CURRENCY>` and `attr.<code>`.

Import rules (docs/guides/csv-import-export.md):
- A new SKU creates a variant (and its product when the slug is new); a known SKU updates it.
- A column that is not in the file is not changed. An empty cell clears the value
  (description, VAT rate, categories, a price, an attribute); an empty status or type
  keeps the current one (new products: draft, physical).
- Product columns must be the same in every row of the product.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import cast

from django.utils.text import slugify

from backend.apps.catalog.attributes import AttributeError_, clean_attributes, defined
from backend.apps.catalog.models import (
    Attribute,
    Category,
    Price,
    Product,
    ProductCategory,
    ProductVariant,
)
from backend.apps.exchange.csvio import Report, Table, parse_decimal
from backend.apps.tenancy.limits import LimitExceeded, Resource, enforce_limit

BASE_COLUMNS = [
    "sku",
    "product_slug",
    "product_name",
    "product_type",
    "product_status",
    "description",
    "vat_rate",
    "categories",
    "variant_status",
]
PRODUCT_COLUMNS = ("product_name", "product_type", "product_status", "description", "vat_rate")
MAX_PRICE = Decimal("9999999999.99")


# --- Export -------------------------------------------------------------------------------


def export_products(store) -> tuple[list[str], list[list]]:
    attributes = list(defined(store).values())
    variants = list(
        ProductVariant.objects.filter(product__store=store)
        .select_related("product")
        .prefetch_related("prices", "product__categories")
        .order_by("product__name", "product_id", "sku")
    )
    currencies = sorted({price.currency for variant in variants for price in variant.prices.all()})
    known = {attribute.code for attribute in attributes}
    free = sorted({key for variant in variants for key in variant.attributes} - known)
    columns = [
        *BASE_COLUMNS,
        *(f"price.{currency}" for currency in currencies),
        *(f"attr.{attribute.code}" for attribute in attributes),
        *(f"attr.{code}" for code in free),
    ]
    rows = []
    for variant in variants:
        product = variant.product
        prices = {price.currency: price.amount for price in variant.prices.all()}
        rows.append(
            [
                variant.sku,
                product.slug,
                product.name,
                product.product_type,
                product.status,
                product.description,
                product.vat_rate_percent,
                "|".join(sorted(category.slug for category in product.categories.all())),
                variant.status,
                *(prices.get(currency) for currency in currencies),
                *(
                    (
                        product.attributes
                        if attribute.level == Attribute.Level.PRODUCT
                        else variant.attributes
                    ).get(attribute.code, "")
                    for attribute in attributes
                ),
                *(variant.attributes.get(code, "") for code in free),
            ]
        )
    return columns, rows


# --- Import -------------------------------------------------------------------------------


@dataclass
class VariantPlan:
    row: int
    sku: str
    variant: ProductVariant | None
    status: str | None = None
    prices: dict[str, Decimal | None] = field(default_factory=dict)
    attributes: dict[str, str] = field(default_factory=dict)


@dataclass
class ProductPlan:
    row: int
    slug: str
    product: Product | None
    cells: dict[str, str]
    attributes: dict[str, str]
    categories: list[Category] | None = None
    variants: list[VariantPlan] = field(default_factory=list)


class _Stop(Exception):
    """A row cannot be saved; the import stops (the caller rolls everything back)."""


def _read_header(table: Table, report: Report):
    prices: dict[str, str] = {}
    attribute_columns: dict[str, str] = {}
    for column in table.columns:
        if column in BASE_COLUMNS:
            continue
        if column.startswith("price."):
            currency = column.removeprefix("price.").strip().upper()
            if len(currency) == 3 and currency.isalpha():
                prices[column] = currency
            else:
                report.error(1, column, "Name price columns price.<currency>, such as price.PLN.")
        elif column.startswith("attr.") and column.removeprefix("attr.").strip():
            attribute_columns[column] = column.removeprefix("attr.").strip()
        else:
            report.error(1, column, "Unknown column.")
    return prices, attribute_columns


def _clean_one(store, level, code, value, attributes, report, row, column) -> str | None:
    """The value as stored ("" clears it), or None after an error."""
    if not value:
        return ""
    try:
        return clean_attributes(store, level, {code: value}, attributes=attributes)[code]
    except AttributeError_ as exc:
        report.error(row, column, str(exc))
        return None


def import_products(store, user, table: Table, report: Report, *, write: bool) -> None:
    """Check every row and, when `write` is set and nothing is wrong, save the changes.

    The caller runs this in a transaction and rolls it back for a check-only run or after
    an error, so the import saves all rows or none."""
    columns = set(table.columns)
    if "sku" not in columns:
        report.error(1, "sku", "The sku column is required.")
        return
    prices, attribute_columns = _read_header(table, report)
    if report.error_count:
        return
    attributes = defined(store)
    product_codes = {code for code, attribute in attributes.items() if attribute.level == "product"}
    categories = {
        category.slug: category
        for category in Category.objects.filter(store=store, status=Category.Status.ACTIVE)
    }

    skus = [values["sku"].upper() for _, values in table.rows]
    existing = {
        variant.sku: variant
        for variant in ProductVariant.objects.filter(
            organization_id=store.organization_id, sku__in=skus
        )
        .select_related("product")
        .prefetch_related("prices", "product__categories")
    }
    slugs = {
        slugify(values.get("product_slug") or values.get("product_name", ""))
        for _, values in table.rows
    }
    products = {
        product.slug: product
        for product in Product.objects.filter(store=store, slug__in=slugs).prefetch_related(
            "categories"
        )
    }

    plans: dict[str, ProductPlan] = {}
    seen: dict[str, int] = {}
    for row, values in table.rows:
        sku = values["sku"].upper()
        if not sku:
            report.error(row, "sku", "The SKU is empty.")
            continue
        if len(sku) > 100:
            report.error(row, "sku", "The SKU is longer than 100 characters.")
            continue
        if sku in seen:
            report.error(row, "sku", f"The SKU is also in row {seen[sku]}.")
            continue
        seen[sku] = row
        variant = existing.get(sku)
        if variant is not None and variant.product.store_id != store.id:
            report.error(row, "sku", "This SKU belongs to a product in another store.")
            continue
        raw_slug = values.get("product_slug", "")
        if raw_slug:
            slug = slugify(raw_slug)
        elif variant is not None:
            slug = variant.product.slug
        else:
            slug = slugify(values.get("product_name", ""))
        if not slug:
            report.error(row, "product_slug", "Give the product's slug or name.")
            continue
        if variant is not None and slug != variant.product.slug:
            report.error(row, "product_slug", "A variant cannot move to another product.")
            continue

        cells = {
            column: values[column]
            for column in (*PRODUCT_COLUMNS, "categories")
            if column in columns
        }
        product_attributes = {
            code: values[column]
            for column, code in attribute_columns.items()
            if code in product_codes
        }
        plan = plans.get(slug)
        if plan is None:
            product = variant.product if variant is not None else products.get(slug)
            plan = plans[slug] = ProductPlan(row, slug, product, cells, product_attributes)
        else:
            for column, value in cells.items():
                if plan.cells[column] != value:
                    report.error(row, column, f"Differs from row {plan.row} of the same product.")
            for code, value in product_attributes.items():
                if plan.attributes[code] != value:
                    report.error(
                        row, f"attr.{code}", f"Differs from row {plan.row} of the same product."
                    )

        variant_plan = VariantPlan(row, sku, variant)
        if "variant_status" in columns and values["variant_status"]:
            status = values["variant_status"].lower()
            if status in ProductVariant.Status.values:
                variant_plan.status = status
            else:
                report.error(row, "variant_status", "Use active or archived.")
        for column, currency in prices.items():
            if not values[column]:
                variant_plan.prices[currency] = None
                continue
            try:
                amount = parse_decimal(values[column])
            except ValueError:
                report.error(row, column, "Write the price as a number, such as 12.50.")
                continue
            if amount < 0 or amount > MAX_PRICE or amount != amount.quantize(Decimal("0.01")):
                report.error(row, column, "Use a price from 0 with up to 2 decimal places.")
                continue
            variant_plan.prices[currency] = amount.quantize(Decimal("0.01"))
        for column, code in attribute_columns.items():
            if code in product_codes:
                continue
            cleaned = _clean_one(
                store, "variant", code, values[column], attributes, report, row, column
            )
            if cleaned is not None:
                variant_plan.attributes[code] = cleaned
        plan.variants.append(variant_plan)

    for plan in plans.values():
        _check_product(store, plan, categories, attributes, report)
    if report.error_count or not write:
        _count(plans, report)
        return
    try:
        for plan in plans.values():
            _save(store, user, plan, report)
    except _Stop:
        return


def _check_product(store, plan: ProductPlan, categories, attributes, report: Report) -> None:
    cells, row, product = plan.cells, plan.row, plan.product
    name = cells.get("product_name")
    if name is not None:
        if not name and product is None:
            report.error(row, "product_name", "A new product needs a name.")
        elif not name:
            report.error(row, "product_name", "The name cannot be empty.")
        elif len(name) > 255:
            report.error(row, "product_name", "The name is longer than 255 characters.")
    elif product is None:
        report.error(row, "product_name", "A new product needs a name.")
    kind = cells.get("product_type", "").lower()
    if kind:
        if kind not in Product.Type.values:
            report.error(row, "product_type", "Use physical or digital.")
        elif product is not None and kind != product.product_type:
            report.error(row, "product_type", "The type of a saved product cannot change.")
    status = cells.get("product_status", "").lower()
    if status and status not in Product.Status.values:
        report.error(row, "product_status", "Use draft, active or archived.")
    vat = cells.get("vat_rate", "")
    if vat:
        try:
            rate = parse_decimal(vat)
        except ValueError:
            report.error(row, "vat_rate", "Write the VAT rate as a number, such as 23.")
        else:
            if not Decimal(0) <= rate < 100 or rate != rate.quantize(Decimal("0.01")):
                report.error(row, "vat_rate", "Use a rate from 0 to 99.99.")
    if "categories" in cells:
        chosen = [part.strip().lower() for part in cells["categories"].split("|") if part.strip()]
        unknown = [slug for slug in chosen if slug not in categories]
        if unknown:
            report.error(row, "categories", f"Unknown categories: {', '.join(unknown)}.")
        plan.categories = [categories[slug] for slug in dict.fromkeys(chosen) if slug in categories]
    for code, value in list(plan.attributes.items()):
        cleaned = _clean_one(store, "product", code, value, attributes, report, row, f"attr.{code}")
        if cleaned is not None:
            plan.attributes[code] = cleaned


def _merged(current: dict, changes: dict[str, str]) -> dict:
    merged = dict(current)
    for code, value in changes.items():
        if value:
            merged[code] = value
        else:
            merged.pop(code, None)
    return merged


def _product_values(plan: ProductPlan) -> dict:
    cells, product = plan.cells, plan.product
    values: dict = {}
    if "product_name" in cells:
        values["name"] = cells["product_name"]
    if cells.get("product_type"):
        values["product_type"] = cells["product_type"].lower()
    if cells.get("product_status"):
        values["status"] = cells["product_status"].lower()
    if "description" in cells:
        values["description"] = cells["description"]
    if "vat_rate" in cells:
        values["vat_rate_percent"] = (
            parse_decimal(cells["vat_rate"]).quantize(Decimal("0.01"))
            if cells["vat_rate"]
            else None
        )
    if plan.attributes:
        values["attributes"] = _merged(product.attributes if product else {}, plan.attributes)
    if product is not None:
        values = {key: value for key, value in values.items() if getattr(product, key) != value}
    return values


def _categories_change(plan: ProductPlan) -> bool:
    if plan.categories is None:
        return False
    if plan.product is None:
        return bool(plan.categories)
    current = {category.id for category in plan.product.categories.all()}
    return current != {category.id for category in plan.categories}


def _variant_changes(plan: VariantPlan) -> tuple[dict, dict[str, Decimal | None]]:
    variant = plan.variant
    values: dict = {}
    if plan.status:
        values["status"] = plan.status
    if plan.attributes:
        values["attributes"] = _merged(variant.attributes if variant else {}, plan.attributes)
    current = {price.currency: price.amount for price in variant.prices.all()} if variant else {}
    prices = {
        currency: amount
        for currency, amount in plan.prices.items()
        if current.get(currency) != amount
    }
    if variant is not None:
        values = {key: value for key, value in values.items() if getattr(variant, key) != value}
    return values, prices


def _count(plans: dict[str, ProductPlan], report: Report) -> None:
    """Totals for a check-only run (the saving run counts while it saves)."""
    for plan in plans.values():
        if plan.product is None:
            report.count("products_created")
        elif _product_values(plan) or _categories_change(plan):
            report.count("products_updated")
        for variant_plan in plan.variants:
            values, prices = _variant_changes(variant_plan)
            if variant_plan.variant is None:
                report.count("variants_created")
            elif values or prices:
                report.count("variants_updated")
            else:
                report.count("rows_unchanged")


def _save(store, user, plan: ProductPlan, report: Report) -> None:
    organization = store.organization
    values = _product_values(plan)
    product = plan.product
    try:
        if product is None:
            if values.get("status", Product.Status.DRAFT) != Product.Status.ARCHIVED:
                enforce_limit(organization, Resource.PRODUCTS)
            product = Product.objects.create(
                organization=organization,
                store=store,
                slug=plan.slug,
                created_by=user,
                **values,
            )
            report.count("products_created")
        else:
            reactivated = (
                product.status == Product.Status.ARCHIVED
                and values.get("status", product.status) != Product.Status.ARCHIVED
            )
            if reactivated:
                enforce_limit(organization, Resource.PRODUCTS)
            categories_change = _categories_change(plan)
            if values:
                for key, value in values.items():
                    setattr(product, key, value)
                product.save(update_fields=(*values, "updated_at"))
            if values or categories_change:
                report.count("products_updated")
    except LimitExceeded as exc:
        # LimitExceeded.detail is the response body {"detail", "code", "resource", "limit"}.
        report.error(plan.row, "", str(cast(dict, exc.detail)["detail"]))
        raise _Stop from None
    if plan.categories is not None and (plan.product is None or _categories_change(plan)):
        ProductCategory.objects.filter(product=product).delete()
        ProductCategory.objects.bulk_create(
            ProductCategory(organization=organization, product=product, category=category)
            for category in plan.categories
        )
    for variant_plan in plan.variants:
        _save_variant(product, variant_plan, report)


def _save_variant(product: Product, plan: VariantPlan, report: Report) -> None:
    values, prices = _variant_changes(plan)
    variant = plan.variant
    if variant is None:
        variant = ProductVariant.objects.create(
            organization_id=product.organization_id, product=product, sku=plan.sku, **values
        )
        report.count("variants_created")
    elif values or prices:
        if values:
            for key, value in values.items():
                setattr(variant, key, value)
            variant.save(update_fields=(*values, "updated_at"))
        report.count("variants_updated")
    else:
        report.count("rows_unchanged")
    for currency, amount in prices.items():
        if amount is None:
            Price.objects.filter(variant=variant, currency=currency).delete()
        else:
            Price.objects.update_or_create(
                variant=variant,
                currency=currency,
                defaults={"amount": amount, "organization_id": product.organization_id},
            )
