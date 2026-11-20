from django.contrib import admin

from backend.apps.catalog.models import Category, Price, Product, ProductImage, ProductVariant


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "organization", "product_type", "status", "updated_at")
    list_filter = ("product_type", "status", "organization", "store")
    search_fields = ("name", "slug", "description", "store__name", "organization__name")
    readonly_fields = ("id", "created_by", "created_at", "updated_at")


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("sku", "product", "organization", "status", "updated_at")
    list_filter = ("status", "organization")
    search_fields = ("sku", "product__name", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Price)
class PriceAdmin(admin.ModelAdmin):
    list_display = ("variant", "amount", "currency", "organization", "updated_at")
    list_filter = ("currency", "organization")
    search_fields = ("variant__sku", "variant__product__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "store", "organization", "parent", "status")
    list_filter = ("status", "organization", "store")
    search_fields = ("name", "slug", "description", "store__name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("product", "original_filename", "content_type", "size_bytes", "position")
    list_filter = ("content_type", "organization")
    search_fields = ("original_filename", "product__name")
    readonly_fields = ("id", "storage_key", "created_by", "created_at")
