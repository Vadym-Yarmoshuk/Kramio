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


def image_response(image, *, cache_control):
    """Stream a ProductImage."""
    return stream_object(
        storage_key=image.storage_key,
        content_type=image.content_type,
        size_bytes=image.size_bytes,
        cache_control=cache_control,
    )
