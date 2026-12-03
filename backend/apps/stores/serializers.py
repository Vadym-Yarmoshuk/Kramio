import re
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils.text import slugify
from rest_framework import serializers

from backend.apps.stores.models import Store

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def storefront_url(store) -> str:
    """Absolute address of the store's public storefront, ending with "/": its own
    domain when active (plan U3.12), else /store/<id>/ on the storefront host."""
    from backend.apps.domains.services import store_base_url

    return store_base_url(store.id)


def store_logo_url(store):
    """Public URL of the store logo; the version parameter busts caches after a change."""
    if not store.logo_storage_key:
        return None
    version = int(store.logo_updated_at.timestamp()) if store.logo_updated_at else 0
    return f"/api/v1/storefront/stores/{store.id}/logo/?v={version}"


class StoreSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(max_length=100, required=False, allow_blank=True)
    logo_url = serializers.SerializerMethodField()
    storefront_url = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = (
            "id",
            "organization",
            "name",
            "slug",
            "default_currency",
            "default_locale",
            "timezone",
            "status",
            "tagline",
            "primary_color",
            "logo_url",
            "storefront_url",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "organization",
            "logo_url",
            "storefront_url",
            "created_at",
            "updated_at",
        )
        # No automatic unique-together validators: the view sets the tenant/parent fields.
        # Uniqueness is checked in validate() or by the DB constraint (IntegrityError).
        validators: list[Any] = []

    def get_logo_url(self, store) -> str | None:
        return store_logo_url(store)

    def get_storefront_url(self, store) -> str:
        return storefront_url(store)

    def validate_primary_color(self, value):
        value = value.strip()
        if value and not HEX_COLOR.match(value):
            raise serializers.ValidationError(
                "Use a hex colour such as #3157D5, or leave it empty."
            )
        return value.upper()

    def validate_default_currency(self, value):
        value = value.strip().upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError("Use a three-letter currency code, such as USD.")
        return value

    def validate_timezone(self, value):
        value = value.strip()
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise serializers.ValidationError(
                "Provide a valid IANA timezone, such as Europe/Warsaw."
            ) from None
        return value

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Store name is required.")
        return value

    def validate(self, attrs):
        instance = self.instance
        candidate = slugify(
            attrs.get("slug") or attrs.get("name") or (instance.slug if instance else "")
        )
        if not candidate:
            raise serializers.ValidationError(
                {"slug": "Provide a name or slug that produces a valid URL slug."}
            )

        organization = self.context["organization"]
        existing = Store.objects.filter(organization=organization, slug=candidate)
        if instance:
            existing = existing.exclude(pk=instance.pk)
        if existing.exists():
            raise serializers.ValidationError(
                {"slug": "This store slug is already in use in this organization."}
            )
        attrs["slug"] = candidate
        if not instance and not attrs.get("name"):
            raise serializers.ValidationError({"name": "Store name is required."})
        return attrs
