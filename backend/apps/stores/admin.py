from django.contrib import admin

from backend.apps.stores.models import Store


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "organization",
        "status",
        "default_currency",
        "created_at",
    )
    list_filter = ("status", "organization", "default_currency")
    search_fields = ("name", "slug", "organization__name")
    readonly_fields = ("id", "created_at", "updated_at")
