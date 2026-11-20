from django.contrib import admin

from backend.apps.checkout.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "provider", "status", "amount", "currency", "created_at", "paid_at")
    list_filter = ("status", "provider")
    search_fields = ("order__id", "provider_reference")
    readonly_fields = (
        "organization",
        "order",
        "provider",
        "provider_reference",
        "status",
        "amount",
        "currency",
        "paid_at",
        "marked_paid_by",
        "created_at",
    )
    exclude = ("updated_at",)

    def has_add_permission(self, request):
        return False
