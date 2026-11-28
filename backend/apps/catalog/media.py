"""Shared helpers for images kept in the private object storage bucket.

This module imports no views, so stores, catalog and storefront code can all use it
without import cycles.
"""

from botocore.exceptions import BotoCoreError, ClientError
from django.http import StreamingHttpResponse

from backend.apps.catalog.object_storage import get_private_object

IMAGE_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
}
STORAGE_ERRORS = (BotoCoreError, ClientError, OSError)


def stream_object(*, storage_key, content_type, size_bytes, cache_control):
    """Stream a stored object. Raises one of STORAGE_ERRORS when storage fails."""
    body = get_private_object(storage_key)["Body"]
    return stream_body(
        body, content_type=content_type, size_bytes=size_bytes, cache_control=cache_control
    )


def stream_body(body, *, content_type, size_bytes, cache_control):
    """Stream an object body that is already open; the body is closed at the end."""

    def chunks():
        try:
            yield from body.iter_chunks(chunk_size=64 * 1024)
        finally:
            body.close()

    response = StreamingHttpResponse(chunks(), content_type=content_type)
    response["Content-Length"] = str(size_bytes)
    response["Cache-Control"] = cache_control
    response["X-Content-Type-Options"] = "nosniff"
    return response


MAX_REQUESTED_WIDTH = 4000


def requested_width(request):
    """The `?w=` image width: an int, None when absent, or ValueError when invalid."""
    raw = request.GET.get("w")
    if raw is None:
        return None
    width = int(raw)  # ValueError for text
    if not 1 <= width <= MAX_REQUESTED_WIDTH:
        raise ValueError(f"w must be between 1 and {MAX_REQUESTED_WIDTH}")
    return width


def image_response(image, *, cache_control, rendition=None):
    """Stream a ProductImage, or one of its WebP renditions (catalog/renditions.py)."""
    if rendition is not None:
        return stream_object(
            storage_key=rendition["key"],
            content_type="image/webp",
            size_bytes=rendition["size"],
            cache_control=cache_control,
        )
    return stream_object(
        storage_key=image.storage_key,
        content_type=image.content_type,
        size_bytes=image.size_bytes,
        cache_control=cache_control,
    )
