"""Demo data: a coffee roastery with products, images, stock, customers and orders.

The data is written directly (not through the checkout services) so it can spread orders
over the last 30 days. It keeps the Core's rules: confirmed physical orders reserve stock
in the warehouse, paid orders have a paid payment, and paid digital orders get their
downloads through the normal delivery service.
"""

from __future__ import annotations

import io
import logging
import random
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F, ProtectedError, RestrictedError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.media import STORAGE_ERRORS
from backend.apps.catalog.models import (
    Attribute,
    AttributeValue,
    Category,
    Price,
    Product,
    ProductCategory,
    ProductImage,
    ProductVariant,
)
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object
from backend.apps.catalog.renditions import make_renditions, storage_keys
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.checkout.tax import tax_breakdown, total_vat
from backend.apps.digital.models import DigitalAsset
from backend.apps.digital.services import grant_for_order
from backend.apps.discounts.models import DiscountCode
from backend.apps.orders.models import (
    Customer,
    Order,
    OrderAllocation,
    OrderItem,
    OrderStatusHistory,
)
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment
from backend.apps.stores.models import Store

logger = logging.getLogger(__name__)

VAT = Decimal("23")
# Demo example of a second rate: the e-books use a reduced rate. Not tax advice; the real
# rate of a product depends on the country and the product.
EBOOK_VAT = Decimal("5")
SHIPPING = Decimal("16.99")


def _rate(product: Product) -> Decimal:
    return VAT if product.vat_rate_percent is None else product.vat_rate_percent


@dataclass
class ProductSpec:
    name: str
    category: str
    description: str
    variants: list[tuple[str, dict[str, str], str]]  # (SKU, attributes, price)
    digital: bool = False
    status: str = Product.Status.ACTIVE
    stock: int = 60
    pages: list[str] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)  # product level, e.g. roast


# Store attributes: (code, name, level, values in order). Shoppers filter by them.
ATTRIBUTES = [
    ("size", "Size", Attribute.Level.VARIANT, ["250 g", "1 kg"]),
    ("roast", "Roast", Attribute.Level.PRODUCT, ["Light", "Medium", "Medium-dark"]),
    ("colour", "Colour", Attribute.Level.VARIANT, ["White", "Black"]),
]

CATEGORIES = [
    ("Coffee", "coffee", None),
    ("Espresso", "espresso", "coffee"),
    ("Filter", "filter", "coffee"),
    ("Brewing equipment", "equipment", None),
    ("Merch", "merch", None),
    ("E-books", "e-books", None),
]

PRODUCTS = [
    ProductSpec(
        "Brazil Santos Espresso",
        "espresso",
        "Chocolate, hazelnut and a long, sweet finish. Medium-dark roast for espresso.",
        [
            ("BR-SANTOS-250", {"size": "250 g"}, "39.00"),
            ("BR-SANTOS-1000", {"size": "1 kg"}, "129.00"),
        ],
        attributes={"roast": "Medium-dark"},
    ),
    ProductSpec(
        "House Blend Espresso",
        "espresso",
        "Our everyday blend of Brazil and Guatemala. Works with milk.",
        [("HOUSE-250", {"size": "250 g"}, "35.00"), ("HOUSE-1000", {"size": "1 kg"}, "119.00")],
        attributes={"roast": "Medium"},
    ),
    ProductSpec(
        "Decaf Colombia",
        "espresso",
        "Sugarcane-process decaf with caramel and red apple.",
        [("DECAF-250", {"size": "250 g"}, "42.00")],
        attributes={"roast": "Medium"},
    ),
    ProductSpec(
        "Ethiopia Yirgacheffe",
        "filter",
        "Washed heirloom varieties: jasmine, bergamot and peach. Light roast.",
        [
            ("ET-YIRGA-250", {"size": "250 g"}, "49.00"),
            ("ET-YIRGA-1000", {"size": "1 kg"}, "159.00"),
        ],
        attributes={"roast": "Light"},
    ),
    ProductSpec(
        "Colombia Huila",
        "filter",
        "Red fruit and panela sweetness from small farms in Huila.",
        [
            ("CO-HUILA-250", {"size": "250 g"}, "45.00"),
            ("CO-HUILA-1000", {"size": "1 kg"}, "149.00"),
        ],
        attributes={"roast": "Light"},
    ),
    ProductSpec(
        "Kenya Kiambu (coming soon)",
        "filter",
        "Blackcurrant and grapefruit. Arrives next month.",
        [("KE-KIAMBU-250", {"size": "250 g"}, "55.00")],
        status=Product.Status.DRAFT,
        attributes={"roast": "Light"},
    ),
    ProductSpec(
        "Pour-over dripper",
        "equipment",
        "Ceramic cone dripper for one or two cups.",
        [
            ("DRIPPER-WHITE", {"colour": "White"}, "89.00"),
            ("DRIPPER-BLACK", {"colour": "Black"}, "89.00"),
        ],
        stock=25,
    ),
    ProductSpec(
        "Hand grinder",
        "equipment",
        "Steel conical burrs, 40 settings from espresso to cold brew.",
        [("GRINDER-HAND", {}, "249.00")],
        stock=12,
    ),
    ProductSpec(
        "Gooseneck kettle",
        "equipment",
        "0.9 l kettle with a thermometer in the lid.",
        [("KETTLE-09", {}, "199.00")],
        stock=15,
    ),
    ProductSpec(
        "Paper filters (100 pcs)",
        "equipment",
        "Bleached filters for cone drippers, size 02.",
        [("FILTERS-02", {}, "19.00")],
        stock=200,
    ),
    ProductSpec(
        "Kramio mug",
        "merch",
        "Stoneware mug, 300 ml.",
        [("MUG-300", {}, "49.00")],
        stock=40,
    ),
    ProductSpec(
        "Canvas tote bag",
        "merch",
        "Heavy cotton tote with the roastery logo.",
        [("TOTE-NATURAL", {}, "39.00")],
        stock=35,
    ),
    ProductSpec(
        "Home brewing guide (PDF)",
        "e-books",
        "Twenty pages on ratios, grind size and water for pour-over and espresso.",
        [("EBOOK-BREWING", {"format": "PDF"}, "29.00")],
        digital=True,
        pages=[
            "Home brewing guide",
            "1. Start with 60 g of coffee per litre of water.",
            "2. Grind just before brewing.",
            "3. Water at 92-96 °C.",
        ],
    ),
    ProductSpec(
        "Latte art basics (PDF)",
        "e-books",
        "Hearts, tulips and rosettas step by step.",
        [("EBOOK-LATTE", {"format": "PDF"}, "19.00")],
        digital=True,
        pages=["Latte art basics", "1. Steam milk to 60 °C.", "2. Pour from high, then low."],
    ),
]

CUSTOMERS = [
    ("Anna", "Nowak"),
    ("Piotr", "Kowalski"),
    ("Katarzyna", "Wiśniewska"),
    ("Tomasz", "Wójcik"),
    ("Magdalena", "Kamińska"),
    ("Michał", "Lewandowski"),
    ("Agnieszka", "Zielińska"),
    ("Jakub", "Szymański"),
    ("Ewa", "Woźniak"),
    ("Paweł", "Dąbrowski"),
    ("Marta", "Kozłowska"),
    ("Krzysztof", "Jankowski"),
    ("Olga", "Mazur"),
    ("Jan", "Kwiatkowski"),
    ("Zofia", "Krawczyk"),
    ("Adam", "Piotrowski"),
]
CITIES = [("Warszawa", "00-001"), ("Kraków", "30-001"), ("Gdańsk", "80-001"), ("Wrocław", "50-001")]
PALETTE = {
    "espresso": ((92, 58, 40), (196, 140, 98)),
    "filter": ((170, 92, 60), (240, 196, 150)),
    "equipment": ((40, 60, 80), (120, 160, 190)),
    "merch": ((60, 90, 70), (170, 205, 170)),
    "e-books": ((70, 60, 110), (180, 170, 230)),
}


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow without scalable default font
        return ImageFont.load_default()


def product_image(name: str, category: str) -> bytes:
    """A simple generated product picture: gradient, initials and the name."""
    top, bottom = PALETTE.get(category, ((60, 60, 60), (200, 200, 200)))
    size = 800
    image = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / size
        draw.line(
            [(0, y), (size, y)],
            fill=tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3)),
        )
    initials = "".join(word[0] for word in name.split()[:2]).upper()
    draw.text((size / 2, size / 2 - 40), initials, fill="white", font=_font(260), anchor="mm")
    draw.text((size / 2, size - 110), name, fill="white", font=_font(40), anchor="mm")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def pdf_document(lines: list[str]) -> bytes:
    """A small PDF, one line of text per page (Pillow can write PDF)."""
    pages = []
    for line in lines:
        page = Image.new("RGB", (1240, 1754), "white")
        ImageDraw.Draw(page).text((120, 160), line, fill="black", font=_font(48))
        pages.append(page)
    buffer = io.BytesIO()
    pages[0].save(buffer, format="PDF", save_all=True, append_images=pages[1:])
    return buffer.getvalue()


def _upload(key: str, data: bytes, content_type: str) -> None:
    upload_private_object(key=key, file=io.BytesIO(data), content_type=content_type)


# --- Removing the demo organization --------------------------------------------------


def _purge(obj, depth: int = 0) -> None:
    """Delete `obj` and first every row that blocks it with on_delete=PROTECT/RESTRICT.

    Used only for the demo organization: everything that blocks it belongs to it (rows
    of other organizations never reference it).
    """
    if depth > 20:
        raise RuntimeError("Too many nested protected relations")
    for _ in range(100):
        try:
            with transaction.atomic():
                obj.delete()
            return
        except (ProtectedError, RestrictedError) as exc:
            blockers = (
                exc.protected_objects if isinstance(exc, ProtectedError) else exc.restricted_objects
            )
            for blocker in list(blockers):
                if blocker.pk is not None:
                    _purge(blocker, depth + 1)
    raise RuntimeError(f"Could not delete {obj!r}")


def remove_organization(organization: Organization) -> int:
    """Delete the organization with all its data and files. Returns deleted file count."""
    keys = [
        *(
            key
            for image in ProductImage.objects.filter(organization=organization)
            for key in storage_keys(image)  # the original and its renditions
        ),
        *DigitalAsset.objects.filter(organization=organization).values_list(
            "storage_key", flat=True
        ),
        *Store.objects.filter(organization=organization)
        .exclude(logo_storage_key="")
        .values_list("logo_storage_key", flat=True),
    ]
    _purge(organization)
    removed = 0
    for key in keys:
        try:
            delete_private_object(key)
            removed += 1
        except STORAGE_ERRORS:
            logger.warning("Demo reset: could not delete %s", key)
    return removed


# --- Creating it ---------------------------------------------------------------------


# Codes visitors can try at checkout: (code, kind, value, minimum items total).
DISCOUNT_CODES = (
    ("WELCOME10", "percent", "10", None),
    ("FREESHIP", "free_shipping", "0", "100.00"),
)


def seed(owner, *, slug: str, rng: random.Random | None = None) -> Organization:
    rng = rng or random.Random(42)
    organization = Organization.objects.create(name="Kramio Demo", slug=slug, status="active")
    Membership.objects.create(
        organization=organization, user=owner, role=Membership.Role.OWNER, status="active"
    )
    store = Store.objects.create(
        organization=organization,
        name="Kramio Coffee Roasters",
        slug="kramio-coffee",
        status=Store.Status.ACTIVE,
        tagline="Fresh specialty coffee, roasted every Monday in Warsaw.",
    )
    checkout_settings(store)  # default shipping methods and checkout rules
    for code, kind, value, min_total in DISCOUNT_CODES:
        DiscountCode.objects.create(
            organization=organization,
            store=store,
            code=code,
            kind=kind,
            value=Decimal(value),
            min_items_total=Decimal(min_total) if min_total else None,
        )
    warehouse = Warehouse.objects.create(organization=organization, name="Warsaw", slug="warsaw")
    for position, (code, name, level, values) in enumerate(ATTRIBUTES):
        attribute = Attribute.objects.create(
            organization=organization,
            store=store,
            code=code,
            name=name,
            level=level,
            position=position,
        )
        AttributeValue.objects.bulk_create(
            AttributeValue(attribute=attribute, value=value, position=index)
            for index, value in enumerate(values)
        )

    categories: dict[str, Category] = {}
    for name, cat_slug, parent in CATEGORIES:
        categories[cat_slug] = Category.objects.create(
            organization=organization,
            store=store,
            name=name,
            slug=cat_slug,
            parent=categories.get(parent) if parent else None,
        )

    variants: list[tuple[ProductVariant, Product, Decimal]] = []
    for spec in PRODUCTS:
        product = Product.objects.create(
            organization=organization,
            store=store,
            name=spec.name,
            slug=spec.name.lower().replace(" ", "-").replace("(", "").replace(")", ""),
            description=spec.description,
            attributes=spec.attributes,
            product_type=Product.Type.DIGITAL if spec.digital else Product.Type.PHYSICAL,
            status=spec.status,
            vat_rate_percent=EBOOK_VAT if spec.digital else None,
            created_by=owner,
        )
        ProductCategory.objects.create(
            organization=organization, product=product, category=categories[spec.category]
        )
        image = product_image(spec.name, spec.category)
        key = (
            f"organizations/{organization.id}/stores/{store.id}/products/{product.id}/"
            f"{uuid.uuid4().hex}.png"
        )
        _upload(key, image, "image/png")
        image_row = ProductImage.objects.create(
            organization=organization,
            product=product,
            storage_key=key,
            original_filename=f"{product.slug}.png",
            content_type="image/png",
            size_bytes=len(image),
            width=800,
            height=800,
            alt_text=spec.name,
            created_by=owner,
        )
        make_renditions(image_row.id)  # now, not via the outbox: the demo is ready at once
        if spec.digital:
            document = pdf_document(spec.pages)
            asset_key = (
                f"organizations/{organization.id}/stores/{store.id}/products/{product.id}/"
                f"digital/{uuid.uuid4().hex}.pdf"
            )
            _upload(asset_key, document, "application/pdf")
            DigitalAsset.objects.create(
                organization=organization,
                product=product,
                name=spec.name.replace(" (PDF)", ""),
                storage_key=asset_key,
                original_filename=f"{product.slug}.pdf",
                content_type="application/pdf",
                size_bytes=len(document),
                sha256="0" * 64,
                created_by=owner,
            )
        for sku, attributes, price in spec.variants:
            variant = ProductVariant.objects.create(
                organization=organization, product=product, sku=sku, attributes=attributes
            )
            Price.objects.create(
                organization=organization, variant=variant, amount=Decimal(price), currency="PLN"
            )
            if not spec.digital:
                StockItem.objects.create(
                    organization=organization,
                    warehouse=warehouse,
                    variant=variant,
                    quantity=spec.stock,
                )
            if spec.status == Product.Status.ACTIVE:
                variants.append((variant, product, Decimal(price)))

    customers = []
    for index, (first, last) in enumerate(CUSTOMERS):
        email = f"{first.lower()}.{index}@example.com".translate(
            str.maketrans("ąćęłńóśźż", "acelnoszz")
        )
        customers.append(
            Customer.objects.create(
                organization=organization, email=email, first_name=first, last_name=last
            )
        )

    _orders(organization, store, warehouse, customers, variants, rng)
    return organization


def _allocate(order):
    """Allocation rows for the order's physical lines in its warehouse (plan U3.6)."""
    quantities = {}
    for item in order.items.filter(product_type=Product.Type.PHYSICAL):
        quantities[item.variant_id] = quantities.get(item.variant_id, 0) + item.quantity
    OrderAllocation.objects.bulk_create(
        OrderAllocation(
            organization_id=order.organization_id,
            order=order,
            warehouse_id=order.warehouse_id,
            variant_id=variant_id,
            quantity=quantity,
        )
        for variant_id, quantity in quantities.items()
    )


def _orders(organization, store, warehouse, customers, variants, rng):
    now = timezone.now()
    outcomes = (
        ["completed"] * 18
        + ["shipped"] * 9
        + ["confirmed_paid"] * 7
        + ["confirmed_unpaid"] * 6
        + ["cancelled"] * 5
    )
    rng.shuffle(outcomes)
    for outcome in outcomes:
        customer = rng.choice(customers)
        lines = rng.sample(variants, k=rng.choice([1, 1, 2, 3]))
        physical = any(product.product_type == Product.Type.PHYSICAL for _, product, _ in lines)
        digital = any(product.product_type == Product.Type.DIGITAL for _, product, _ in lines)
        city, postal = rng.choice(CITIES)
        address = {
            "first_name": customer.first_name,
            "last_name": customer.last_name,
            "line1": f"ul. Kawowa {rng.randint(1, 120)}",
            "city": city,
            "postal_code": postal,
            "country_code": "PL",
        }
        quantities = [rng.choice([1, 1, 1, 2]) for _ in lines]
        items_total = sum(price * qty for (_, _, price), qty in zip(lines, quantities, strict=True))
        shipping = SHIPPING if physical else Decimal("0.00")
        gross = items_total + shipping
        paid = outcome in ("completed", "shipped", "confirmed_paid")
        status = {
            "completed": Order.Status.COMPLETED,
            "shipped": Order.Status.SHIPPED,
            "cancelled": Order.Status.CANCELLED,
        }.get(outcome, Order.Status.CONFIRMED)
        breakdown = tax_breakdown(
            (
                (_rate(product), price * quantity)
                for (_, product, price), quantity in zip(lines, quantities, strict=True)
            ),
            shipping=shipping,
            shipping_rate=VAT,
        )
        order = Order.objects.create(
            organization=organization,
            store=store,
            warehouse=warehouse if physical else None,
            customer=customer,
            shipping_address=address if physical else {},
            billing_address=address,
            status=status,
            currency="PLN",
            source=Order.Source.CHECKOUT,
            payment_status=(
                Order.PaymentStatus.PAID
                if paid
                else Order.PaymentStatus.CANCELLED
                if outcome == "cancelled"
                else Order.PaymentStatus.PENDING
            ),
            shipping_method="courier" if physical else "",
            shipping_method_name="Courier" if physical else "",
            tax_rate_percent=VAT,
            shipping_total=shipping,
            tax_breakdown=breakdown,
            tax_total=total_vat(breakdown),
            terms_version="1",
            terms_accepted_at=now,
            digital_delivery_consent_at=now if digital else None,
        )
        for (variant, product, price), quantity in zip(lines, quantities, strict=True):
            OrderItem.objects.create(
                order=order,
                variant=variant,
                product_name=product.name,
                sku=variant.sku,
                product_type=product.product_type,
                quantity=quantity,
                unit_price=price,
                tax_rate_percent=_rate(product),
            )
            # Confirmed physical orders hold a reservation, as the checkout would make.
            if status == Order.Status.CONFIRMED and product.product_type == Product.Type.PHYSICAL:
                StockItem.objects.filter(warehouse=warehouse, variant=variant).update(
                    reserved_quantity=F("reserved_quantity") + quantity
                )
        if order.warehouse_id and status != Order.Status.CANCELLED:
            _allocate(order)
        history = ["confirmed"]
        if status in (Order.Status.SHIPPED, Order.Status.COMPLETED):
            history.append("shipped")
        if status == Order.Status.COMPLETED:
            history.append("completed")
        if status == Order.Status.CANCELLED:
            history.append("cancelled")
        previous = ""
        for step in history:
            OrderStatusHistory.objects.create(order=order, from_status=previous, to_status=step)
            previous = step
        provider = rng.choice(["bank_transfer", "fake_online"])
        Payment.objects.create(
            organization=organization,
            order=order,
            provider=provider,
            amount=gross,
            currency="PLN",
            status=(
                Payment.Status.PAID
                if paid
                else Payment.Status.CANCELLED
                if outcome == "cancelled"
                else Payment.Status.PENDING
            ),
            paid_at=now if paid else None,
        )
        created = now - timedelta(days=rng.uniform(0, 29), hours=rng.uniform(0, 12))
        Order.objects.filter(pk=order.pk).update(created_at=created, updated_at=created)
        OrderStatusHistory.objects.filter(order=order).update(created_at=created)
        if paid:
            grant_for_order(order)


def demo_slug() -> str:
    return getattr(settings, "DEMO_ORGANIZATION_SLUG", "kramio-demo")
