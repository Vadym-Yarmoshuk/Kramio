from django.contrib import admin

from backend.apps.organizations.models import Invitation, Membership, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "status", "created_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("name", "slug")
    readonly_fields = ("id", "created_at", "updated_at")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "role", "status", "joined_at", "created_at")
    list_filter = ("role", "status", "organization")
    search_fields = ("user__email", "organization__name", "organization__slug")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "organization",
        "role",
        "expires_at",
        "accepted_at",
        "revoked_at",
    )
    list_filter = ("role", "organization", "accepted_at", "revoked_at")
    search_fields = ("email", "organization__name")
    readonly_fields = (
        "id",
        "token_hash",
        "created_by",
        "created_at",
        "accepted_at",
        "revoked_at",
    )
