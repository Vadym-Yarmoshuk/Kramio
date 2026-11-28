"""Catalog reacts to its own events. Every handler is safe to run more than once."""

from django.conf import settings

from backend.apps.catalog.renditions import make_renditions
from backend.apps.events.registry import subscribe


@subscribe(
    "product_image.uploaded",
    name="catalog.make_image_renditions",
    queue=settings.CELERY_TASK_DEFAULT_QUEUE,
)
def make_image_renditions(event):
    make_renditions(event.aggregate_id)
