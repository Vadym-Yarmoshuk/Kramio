from decimal import Decimal
from typing import Any

from django.utils.text import slugify
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from backend.apps.catalog.attributes import AttributeError_, clean_attributes
from backend.apps.catalog.models import Category, Price, Product, ProductCategory, ProductVariant
from backend.apps.stores.models import Store


class CategorySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "status")


class ProductSerializer(serializers.ModelSerializer):
    store_id = serializers.PrimaryKeyRelatedField(
        source="store",
        queryset=Store.objects.none(),
        required=False,
    )
    organization_id = serializers.UUIDField(read_only=True)
    # Optional: validate() derives it from the name when it is empty.
    slug = serializers.SlugField(max_length=255, required=False, allow_blank=True)
    categories = serializers.SerializerMethodField()
    vat_rate_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=Decimal("99.99"),
        required=False,
        allow_null=True,
        help_text="VAT rate in percent; empty: the store's rate.",
    )
    attributes = serializers.DictField(
        child=serializers.CharField(max_length=255, allow_blank=True),
        required=False,
        help_text='Product-level attribute values by code, for example {"brand": "Acme"}.',
    )
    category_ids = serializers.PrimaryKeyRelatedField(
        source="categories",
        queryset=Category.objects.none(),
        many=True,
        required=False,
        write_only=True,
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "organization_id",
            "store_id",
            "product_type",
            "name",
            "slug",
            "description",
            "status",
            "vat_rate_percent",
            "attributes",
            "categories",
            "category_ids",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "organization_id", "created_at", "updated_at")
        # No automatic unique-together validators: the view sets the tenant/parent fields.
        # Uniqueness is checked in validate() or by the DB constraint (IntegrityError).
        validators: list[Any] = []

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context.get("organization")
        if organization is not None:
            fields["store_id"].queryset = Store.objects.filter(organization=organization)
            fields["category_ids"].child_relation.queryset = Category.objects.filter(
                organization=organization,
                status=Category.Status.ACTIVE,
            )
        return fields

    @extend_schema_field(CategorySummarySerializer(many=True))
    def get_categories(self, instance):
        return CategorySummarySerializer(instance.categories.all(), many=True).data

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Product name is required.")
        return value

    def validate(self, attrs):
        instance = self.instance
        store = attrs.get("store", instance.store if instance else None)
        if store is None:
            raise serializers.ValidationError({"store_id": "Select a store for this product."})
        if instance and "store" in attrs and attrs["store"].id != instance.store_id:
            raise serializers.ValidationError(
                {"store_id": "A product cannot be moved to another store."}
            )
        if "attributes" in attrs:
            try:
                attrs["attributes"] = clean_attributes(store, "product", attrs["attributes"])
            except AttributeError_ as exc:
                raise serializers.ValidationError({"attributes": str(exc)}) from None
        categories = attrs.get("categories")
        if categories is not None and any(category.store_id != store.id for category in categories):
            raise serializers.ValidationError(
                {"category_ids": "All categories must belong to the product's store."}
            )

        slug = slugify(
            attrs.get("slug") or attrs.get("name") or (instance.slug if instance else "")
        )
        if not slug:
            raise serializers.ValidationError(
                {"slug": "Provide a name or slug that produces a valid URL slug."}
            )
        existing = Product.objects.filter(store=store, slug=slug)
        if instance:
            existing = existing.exclude(pk=instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"slug": "This product slug is already in use in this store."}
            )
        attrs["slug"] = slug
        if not instance and not attrs.get("name"):
            raise serializers.ValidationError({"name": "Product name is required."})
        return attrs

    def create(self, validated_data):
        categories = validated_data.pop("categories", [])
        product = Product.objects.create(**validated_data)
        ProductCategory.objects.bulk_create(
            [
                ProductCategory(
                    organization=product.organization,
                    product=product,
                    category=category,
                )
                for category in categories
            ]
        )
        return product

    def update(self, instance, validated_data):
        categories = validated_data.pop("categories", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if categories is not None:
            ProductCategory.objects.filter(product=instance).delete()
            ProductCategory.objects.bulk_create(
                [
                    ProductCategory(
                        organization=instance.organization,
                        product=instance,
                        category=category,
                    )
                    for category in categories
                ]
            )
        return instance


class CategorySerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=100, required=False, allow_blank=True)
    organization_id = serializers.UUIDField(read_only=True)
    store_id = serializers.PrimaryKeyRelatedField(
        source="store",
        queryset=Store.objects.none(),
        required=False,
    )
    parent_id = serializers.PrimaryKeyRelatedField(
        source="parent",
        queryset=Category.objects.none(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Category
        fields = (
            "id",
            "organization_id",
            "store_id",
            "parent_id",
            "name",
            "slug",
            "description",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "organization_id", "created_at", "updated_at")
        # No automatic unique-together validators: the view sets the tenant/parent fields.
        # Uniqueness is checked in validate() or by the DB constraint (IntegrityError).
        validators: list[Any] = []

    def get_fields(self):
        fields = super().get_fields()
        organization = self.context.get("organization")
        if organization is not None:
            fields["store_id"].queryset = Store.objects.filter(organization=organization)
            fields["parent_id"].queryset = Category.objects.filter(organization=organization)
        return fields

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Category name is required.")
        return value

    def validate(self, attrs):
        instance = self.instance
        store = attrs.get("store", instance.store if instance else None)
        if store is None:
            raise serializers.ValidationError({"store_id": "Select a store for this category."})
        if instance and "store" in attrs and attrs["store"].id != instance.store_id:
            raise serializers.ValidationError(
                {"store_id": "A category cannot be moved to another store."}
            )

        parent = attrs.get("parent", instance.parent if instance else None)
        if parent and parent.store_id != store.id:
            raise serializers.ValidationError(
                {"parent_id": "Parent category must belong to this store."}
            )
        if parent and parent.status != Category.Status.ACTIVE:
            raise serializers.ValidationError({"parent_id": "Parent category must be active."})
        if instance and parent:
            ancestor = parent
            while ancestor is not None:
                if ancestor.id == instance.id:
                    raise serializers.ValidationError(
                        {"parent_id": "A category cannot be its own ancestor."}
                    )
                ancestor = ancestor.parent

        slug = slugify(
            attrs.get("slug") or attrs.get("name") or (instance.slug if instance else "")
        )
        if not slug:
            raise serializers.ValidationError(
                {"slug": "Provide a name or slug that produces a valid URL slug."}
            )
        existing = Category.objects.filter(store=store, slug=slug)
        if instance:
            existing = existing.exclude(pk=instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"slug": "This category slug is already in use in this store."}
            )
        attrs["slug"] = slug
        if not instance and not attrs.get("name"):
            raise serializers.ValidationError({"name": "Category name is required."})
        return attrs


class PriceSerializer(serializers.ModelSerializer):
    variant_id = serializers.UUIDField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)

    class Meta:
        model = Price
        fields = ("id", "variant_id", "amount", "currency", "created_at", "updated_at")
        read_only_fields = ("id", "variant_id", "created_at", "updated_at")
        # No automatic unique-together validators: the view sets the tenant/parent fields.
        # Uniqueness is checked in validate() or by the DB constraint (IntegrityError).
        validators: list[Any] = []

    def validate_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter currency code, such as USD.")
        return value


class ProductVariantSerializer(serializers.ModelSerializer):
    # Free-form options such as {"color": "red", "size": "M"}; values are text.
    attributes = serializers.DictField(
        child=serializers.CharField(max_length=255, allow_blank=True), required=False
    )
    product_id = serializers.UUIDField(read_only=True)
    prices = PriceSerializer(many=True, read_only=True)

    class Meta:
        model = ProductVariant
        fields = (
            "id",
            "product_id",
            "sku",
            "attributes",
            "status",
            "prices",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "product_id", "created_at", "updated_at", "prices")
        # No automatic unique-together validators: the view sets the tenant/parent fields.
        # Uniqueness is checked in validate() or by the DB constraint (IntegrityError).
        validators: list[Any] = []

    def validate_sku(self, value):
        value = value.strip().upper()
        if not value:
            raise serializers.ValidationError("SKU is required.")
        return value

    def validate_attributes(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Attributes must be a JSON object.")
        store = self.context.get("store")
        if store is None:
            return value
        try:
            return clean_attributes(store, "variant", value)
        except AttributeError_ as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate(self, attrs):
        sku = attrs.get("sku", self.instance.sku if self.instance else "")
        organization = self.context["organization"]
        existing = ProductVariant.objects.filter(organization=organization, sku=sku)
        if self.instance:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"sku": "This SKU is already in use in this organization."}
            )
        if not self.instance and not sku:
            raise serializers.ValidationError({"sku": "SKU is required."})
        return attrs
