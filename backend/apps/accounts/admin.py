from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import PlatformUserChangeForm, PlatformUserCreationForm
from .models import User


@admin.register(User)
class PlatformUserAdmin(UserAdmin):
    form = PlatformUserChangeForm
    add_form = PlatformUserCreationForm
    ordering = ("email",)
    list_display = ("email", "display_name", "is_staff", "is_active")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("display_name", "avatar_url", "email_verified")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Important dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    # Timestamps are set by the model (auto_now) or by sign-in, never edited by hand.
    readonly_fields = ("last_login", "created_at", "updated_at")
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)
    search_fields = ("email", "display_name")
