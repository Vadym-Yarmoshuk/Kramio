from django.contrib import admin

from backend.apps.domains.models import StoreDomain


@admin.register(StoreDomain)
class StoreDomainAdmin(admin.ModelAdmin):
    list_display = ("hostname", "store", "status", "problem", "verified_at", "last_checked_at")
    list_filter = ("status", "problem")
    search_fields = ("hostname",)
    readonly_fields = ("token", "created_at", "updated_at")
