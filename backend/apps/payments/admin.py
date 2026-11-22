from django.contrib import admin

from backend.apps.payments.models import Payment, PaymentEvent, Refund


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


@admin.register(PaymentEvent)
class PaymentEventAdmin(admin.ModelAdmin):
    """Provider notifications; `needs_review` and `rejected` events need a person."""

    list_display = ("received_at", "provider", "event_type", "outcome", "payment")
    list_filter = ("outcome", "provider", "event_type")
    search_fields = ("event_id", "payment__id")
    readonly_fields = [field.name for field in PaymentEvent._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ("created_at", "payment", "amount", "currency", "status", "created_by")
    list_filter = ("status",)
    readonly_fields = [field.name for field in Refund._meta.fields]

    def has_add_permission(self, request):
        return False
