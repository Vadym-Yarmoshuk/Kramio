from django.conf import settings
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from backend.apps.digital.models import DigitalAsset, DigitalDelivery, DownloadRecord
from backend.apps.digital.services import DownloadUnavailable, availability

UNAVAILABLE_REASONS = tuple(sorted(DownloadUnavailable.MESSAGES))
UNAVAILABLE_REASON = serializers.ChoiceField(choices=UNAVAILABLE_REASONS, allow_null=True)
DELIVERY_ACTIONS = ("revoke", "restore", "renew")


def max_file_bytes() -> int:
    return int(getattr(settings, "DIGITAL_MAX_FILE_MB", 200)) * 1024 * 1024


class PolicyFields(serializers.Serializer):
    # Empty (null, or an empty form field) means no limit.
    download_limit = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=10_000
    )
    access_days = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=3650
    )


class DigitalAssetUploadSerializer(PolicyFields):
    file = serializers.FileField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_file(self, value):
        if value.size == 0:
            raise serializers.ValidationError("The file is empty.")
        if value.size > max_file_bytes():
            raise serializers.ValidationError(
                f"The file is larger than {settings.DIGITAL_MAX_FILE_MB} MB."
            )
        return value


class DigitalAssetFileSerializer(serializers.Serializer):
    file = serializers.FileField()

    validate_file = DigitalAssetUploadSerializer.validate_file


class DigitalAssetUpdateSerializer(PolicyFields):
    name = serializers.CharField(required=False, max_length=255)
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name is required.")
        return value


class DigitalAssetSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)
    delivery_count = serializers.SerializerMethodField()

    class Meta:
        model = DigitalAsset
        fields = (
            "id",
            "product_id",
            "name",
            "original_filename",
            "content_type",
            "size_bytes",
            "sha256",
            "version",
            "download_limit",
            "access_days",
            "is_active",
            "delivery_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_delivery_count(self, instance) -> int:
        return instance.deliveries.count()


class DeliveryActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=DELIVERY_ACTIONS)


class DownloadRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = DownloadRecord
        fields = ("id", "asset_version", "ip_network", "user_agent", "created_at")
        read_only_fields = fields


class DigitalDeliverySerializer(serializers.ModelSerializer):
    order_item_id = serializers.UUIDField(read_only=True)
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    asset_id = serializers.UUIDField(read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    asset_version = serializers.IntegerField(source="asset.version", read_only=True)
    downloads_left = serializers.IntegerField(read_only=True, allow_null=True)
    unavailable_reason = serializers.SerializerMethodField()
    last_download_at = serializers.SerializerMethodField()

    class Meta:
        model = DigitalDelivery
        fields: tuple[str, ...] = (
            "id",
            "order_item_id",
            "product_name",
            "asset_id",
            "asset_name",
            "asset_version",
            "status",
            "revoked_reason",
            "download_limit",
            "downloads_used",
            "downloads_left",
            "expires_at",
            "unavailable_reason",
            "last_download_at",
            "created_at",
        )
        read_only_fields = fields

    @extend_schema_field(UNAVAILABLE_REASON)
    def get_unavailable_reason(self, instance) -> str | None:
        return availability(instance)

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_last_download_at(self, instance):
        record = instance.downloads.order_by("-created_at").first()
        return serializers.DateTimeField().to_representation(record.created_at) if record else None


class DigitalDeliveryDetailSerializer(DigitalDeliverySerializer):
    downloads = DownloadRecordSerializer(many=True, read_only=True)

    class Meta(DigitalDeliverySerializer.Meta):
        fields = (*DigitalDeliverySerializer.Meta.fields, "downloads")
        read_only_fields = fields


class PublicDownloadSerializer(serializers.Serializer):
    """What the buyer sees on the order page. No storage keys or internal IDs of assets."""

    id = serializers.UUIDField()
    name = serializers.CharField(source="asset.name")
    filename = serializers.CharField(source="asset.original_filename")
    size_bytes = serializers.IntegerField(source="asset.size_bytes")
    version = serializers.IntegerField(source="asset.version")
    download_limit = serializers.IntegerField(allow_null=True)
    downloads_left = serializers.IntegerField(allow_null=True)
    expires_at = serializers.DateTimeField(allow_null=True)
    unavailable_reason = serializers.SerializerMethodField()

    @extend_schema_field(UNAVAILABLE_REASON)
    def get_unavailable_reason(self, instance) -> str | None:
        return availability(instance)


class DownloadLinkSerializer(serializers.Serializer):
    url = serializers.CharField()
    expires_at = serializers.DateTimeField()
