import uuid

from django.conf import settings
from django.db import models

from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.querysets import TenantManager


class Product(models.Model):
    objects = TenantManager()

    class Type(models.TextChoices):
        PHYSICAL = "physical", "Physical"
        DIGITAL = "digital", "Digital"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="products",
    )
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="products",
    )
    product_type = models.CharField(max_length=20, choices=Type.choices, default=Type.PHYSICAL)
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    # VAT rate in percent for this product; empty: the store's rate (checkout settings).
    vat_rate_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    # Product-level attribute values, keyed by Attribute.code (for example {"brand": "Acme"}).
    attributes = models.JSONField(default=dict, blank=True)
    categories: models.ManyToManyField[Category, ProductCategory] = models.ManyToManyField(
        "Category",
        through="ProductCategory",
        related_name="products",
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_products",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("store", "slug"),
                name="product_unique_store_slug",
            ),
            models.CheckConstraint(
                condition=models.Q(vat_rate_percent__isnull=True)
                | models.Q(vat_rate_percent__gte=0, vat_rate_percent__lt=100),
                name="product_vat_rate_range",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "status")),
            models.Index(fields=("store", "status")),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.store})"


class ProductVariant(models.Model):
    objects = TenantManager()

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="product_variants",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )
    sku = models.CharField(max_length=100)
    attributes = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "sku"),
                name="variant_unique_org_sku",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "status")),
            models.Index(fields=("product", "status")),
        ]

    def __str__(self) -> str:
        return f"{self.sku} ({self.product})"


class Price(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="prices",
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.CASCADE,
        related_name="prices",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("variant", "currency"),
                name="price_unique_variant_currency",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="price_amount_nonnegative",
            ),
        ]
        indexes = [models.Index(fields=("organization", "currency"))]

    def __str__(self) -> str:
        return f"{self.amount} {self.currency} ({self.variant.sku})"


class Category(models.Model):
    objects = TenantManager()

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="categories",
    )
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="categories",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        related_name="children",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=100)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("store", "slug"),
                name="category_unique_store_slug",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "status")),
            models.Index(fields=("store", "status")),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.store})"


class ProductCategory(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="product_category_links",
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("product", "category"),
                name="product_category_unique_pair",
            ),
        ]
        indexes = [models.Index(fields=("organization", "category"))]


class ProductImage(models.Model):
    objects = TenantManager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="product_images",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
    )
    storage_key = models.CharField(max_length=1024, unique=True)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    alt_text = models.CharField(max_length=255, blank=True)
    position = models.PositiveIntegerField(default=0)
    # Smaller WebP copies by width: {"320": {"key", "width", "height", "size"}, ...}.
    # Made in the background after the upload (catalog/renditions.py).
    renditions = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_product_images",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=("organization", "product", "position")),
        ]
        ordering = ("position", "created_at")

    def __str__(self) -> str:
        return f"Image for {self.product}"


from backend.apps.catalog.inventory_models import StockItem, Warehouse  # noqa: E402,F401


class Attribute(models.Model):
    """A store's product attribute (size, colour, brand). Products and variants keep their
    values in `attributes` under the attribute's code; the store's filters and the
    product page's pickers use the defined attributes and values in their order."""

    objects = TenantManager()

    class Level(models.TextChoices):
        PRODUCT = "product", "Product (for example brand)"
        VARIANT = "variant", "Variant (for example size, colour)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="attributes")
    code = models.SlugField(max_length=50)
    name = models.CharField(max_length=100)
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.VARIANT)
    filterable = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("position", "name")
        constraints = [
            models.UniqueConstraint(fields=("store", "code"), name="attribute_unique_code"),
        ]

    def __str__(self) -> str:
        return self.name


class AttributeValue(models.Model):
    """An allowed value of an attribute, in the order the store shows them."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    attribute = models.ForeignKey(Attribute, on_delete=models.CASCADE, related_name="values")
    value = models.CharField(max_length=100)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "value")
        constraints = [
            models.UniqueConstraint(fields=("attribute", "value"), name="attribute_value_unique"),
        ]

    def __str__(self) -> str:
        return self.value
