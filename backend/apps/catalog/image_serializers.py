import io
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

from backend.apps.catalog.media import IMAGE_FORMATS as IMAGE_CONTENT_TYPES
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
        clean, width, height = strip_metadata(value, image_format)
        self.context["image_metadata"] = {
            "format": image_format,
            "width": width,
            "height": height,
        }
        return clean


def strip_metadata(uploaded, image_format):
    """Re-encode an image without EXIF/XMP/comments (they can hold GPS positions and
    camera details, and storefront images are public). The EXIF orientation is applied
    to the pixels first; the colour profile is kept. Animated images keep their first
    frame. Returns (file, width, height)."""
    with Image.open(uploaded) as source:
        icc_profile = source.info.get("icc_profile")
        image = ImageOps.exif_transpose(source)
        if image_format == "JPEG" and image.mode not in ("RGB", "L", "CMYK"):
            image = image.convert("RGB")
        options: dict = {"icc_profile": icc_profile} if icc_profile else {}
        if image_format in ("JPEG", "WEBP"):
            options["quality"] = 90
        buffer = io.BytesIO()
        image.save(buffer, format=image_format, optimize=True, **options)
        width, height = image.size
    _, content_type = IMAGE_CONTENT_TYPES[image_format]
    clean = SimpleUploadedFile(uploaded.name, buffer.getvalue(), content_type=content_type)
    return clean, width, height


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
