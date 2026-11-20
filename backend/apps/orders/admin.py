from django.contrib import admin

from backend.apps.orders.models import Customer, CustomerAddress, Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = ("variant", "product_name", "sku", "quantity", "unit_price")


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("email", "first_name", "last_name", "organization", "created_at")
    search_fields = ("email", "first_name", "last_name")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(CustomerAddress)
class CustomerAddressAdmin(admin.ModelAdmin):
    list_display = ("customer", "address_type", "city", "country_code", "is_default")
    list_filter = ("address_type", "country_code", "is_default")
    search_fields = ("customer__email", "line1", "city", "postal_code")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "store", "customer", "status", "currency", "created_at")
    list_filter = ("status", "currency")
    search_fields = ("id", "customer__email", "customer__last_name")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (OrderItemInline,)
