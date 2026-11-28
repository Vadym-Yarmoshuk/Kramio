"""Smaller WebP copies (renditions) of product images.

Storefront cards, thumbnails and link previews do not need the full upload. After an
upload, the `product_image.uploaded` event makes one WebP copy per width in
PRODUCT_IMAGE_WIDTHS that is smaller than the original (no upscaling). Until they exist,
and for larger sizes, the original is served. Making renditions is safe to repeat: only
missing widths are made.
"""

from __future__ import annotations

import io
import logging

from django.conf import settings
from django.db import transaction
from PIL import Image

from backend.apps.catalog.media import STORAGE_ERRORS
from backend.apps.catalog.models import ProductImage
from backend.apps.catalog.object_storage import (
    delete_private_object,
    get_private_object,
    upload_private_object,
)

logger = logging.getLogger(__name__)

CONTENT_TYPE = "image/webp"
QUALITY = 80


def rendition_key(image: ProductImage, width: int) -> str:
    return f"{image.storage_key.rsplit('.', 1)[0]}-w{width}.webp"


def missing_widths(image: ProductImage) -> list[int]:
    return [
        width
        for width in settings.PRODUCT_IMAGE_WIDTHS
        if width < image.width and str(width) not in image.renditions
    ]


def pick(image: ProductImage, width: int) -> dict | None:
    """The smallest rendition at least `width` wide; None means: serve the original."""
    fitting = [item for item in image.renditions.values() if item["width"] >= width]
    return min(fitting, key=lambda item: item["width"]) if fitting else None


def storage_keys(image: ProductImage) -> list[str]:
    """The original and every rendition, for deleting the image."""
    return [image.storage_key, *(item["key"] for item in image.renditions.values())]


def _resized(source: Image.Image, width: int) -> Image.Image:
    height = max(1, round(source.height * width / source.width))
    mode = "RGBA" if "A" in source.getbands() or "transparency" in source.info else "RGB"
    return source.convert(mode).resize((width, height), Image.Resampling.LANCZOS)


def make_renditions(image_id) -> int:
    """Make the missing renditions of one image. Returns how many were made."""
    image = ProductImage.objects.filter(pk=image_id).first()
    if image is None or not (widths := missing_widths(image)):
        return 0
    body = get_private_object(image.storage_key)["Body"]
    try:
        data = body.read()
    finally:
        body.close()

    made: dict[str, dict] = {}
    with Image.open(io.BytesIO(data)) as source:
        options = (
            {"icc_profile": source.info["icc_profile"]} if "icc_profile" in source.info else {}
        )
        for width in widths:
            copy = _resized(source, width)
            buffer = io.BytesIO()
            copy.save(buffer, format="WEBP", quality=QUALITY, method=6, **options)
            key = rendition_key(image, width)
            upload_private_object(key=key, file=buffer, content_type=CONTENT_TYPE)
            made[str(width)] = {
                "key": key,
                "width": width,
                "height": copy.height,
                "size": buffer.getbuffer().nbytes,
            }

    with transaction.atomic():
        current = ProductImage.objects.select_for_update().filter(pk=image.pk).first()
        if current is None:  # deleted while we worked: do not leave files behind
            delete_quietly(item["key"] for item in made.values())
            return 0
        current.renditions = {**current.renditions, **made}
        current.save(update_fields=["renditions"])
    return len(made)


def delete_quietly(keys) -> None:
    for key in keys:
        try:
            delete_private_object(key)
        except STORAGE_ERRORS:
            logger.warning("Could not delete %s from object storage", key)
