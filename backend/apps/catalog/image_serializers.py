from pathlib import Path

from django.conf import settings
from django.urls import reverse
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

from backend.apps.catalog.models import ProductImage


class ProductImageUploadSerializer(serializers.Serializer):
    image = serializers.FileField()
    alt_text = serializers.CharField(max_length=255, required=False, allow_blank=True)
    position = serializers.IntegerField(min_value=0, required=False, default=0)

    def validate_image(self, value):
        if value.size > settings.MAX_PRODUCT_IMAGE_SIZE:
            raise serializers.ValidationError("Image file must be 10 MB or smaller.")
        try:
            image = Image.open(value)
            image_format = image.format
            width, height = image.size
            if width > 12000 or height > 12000 or width * height > 40_000_000:
                raise serializers.ValidationError("Image dimensions are too large.")
            image.verify()
        except UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError:
            raise serializers.ValidationError("Upload a valid PNG, JPEG, or WebP image.") from None
        if image_format not in {"PNG", "JPEG", "WEBP"}:
            raise serializers.ValidationError("Only PNG, JPEG, and WebP images are supported.")
        value.seek(0)
        self.context["image_metadata"] = {
            "format": image_format,
            "width": width,
            "height": height,
        }
        return value


class ProductImageSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = (
            "id",
            "product_id",
            "original_filename",
            "content_type",
            "size_bytes",
            "width",
            "height",
            "alt_text",
            "position",
            "image_url",
            "created_at",
        )
        read_only_fields = fields

    def get_image_url(self, instance) -> str:
        path = reverse("product-image-content", kwargs={"image_id": instance.id})
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path


class ProductImageUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ("alt_text", "position")

    def validate_alt_text(self, value):
        return value.strip()


def safe_original_filename(value):
    filename = Path(value.replace("\\", "/")).name
    return filename[:255] or "image"
