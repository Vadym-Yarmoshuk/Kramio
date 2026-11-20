from django.contrib import admin

from backend.apps.identity.models import ExternalIdentity


@admin.register(ExternalIdentity)
class ExternalIdentityAdmin(admin.ModelAdmin):
    list_display = ("user", "provider", "issuer", "subject", "last_login_at")
    list_filter = ("provider", "email_verified_at_login")
    search_fields = ("user__email", "issuer", "subject", "email_at_login")
    readonly_fields = ("id", "created_at", "last_login_at")
