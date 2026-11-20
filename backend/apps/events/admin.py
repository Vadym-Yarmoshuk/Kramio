from django.contrib import admin

from backend.apps.events.models import EventDelivery, OutboxEvent


class EventDeliveryInline(admin.TabularInline):
    model = EventDelivery
    extra = 0
    can_delete = False
    fields = ("handler", "status", "attempts", "last_error", "updated_at")
    readonly_fields = fields


@admin.register(OutboxEvent)
class OutboxEventAdmin(admin.ModelAdmin):
    list_display = ("event_type", "aggregate_id", "organization", "created_at", "published_at")
    list_filter = ("event_type", ("published_at", admin.EmptyFieldListFilter))
    search_fields = ("aggregate_id", "event_type")
    # sensitive_payload is deliberately not shown.
    fields = (
        "event_type",
        "event_version",
        "aggregate_type",
        "aggregate_id",
        "organization",
        "store_id",
        "payload",
        "correlation_id",
        "created_at",
        "published_at",
        "attempts",
        "next_attempt_at",
        "last_error",
    )
    readonly_fields = fields
    inlines = (EventDeliveryInline,)

    def has_add_permission(self, request):
        return False


@admin.register(EventDelivery)
class EventDeliveryAdmin(admin.ModelAdmin):
    list_display = ("handler", "status", "attempts", "event", "updated_at")
    list_filter = ("status", "handler")
    readonly_fields = ("event", "handler", "status", "attempts", "last_error", "created_at")
    exclude = ("updated_at",)

    def has_add_permission(self, request):
        return False
