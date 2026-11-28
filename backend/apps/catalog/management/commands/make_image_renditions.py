from django.core.management.base import BaseCommand

from backend.apps.catalog.media import STORAGE_ERRORS
from backend.apps.catalog.models import ProductImage
from backend.apps.catalog.renditions import make_renditions, missing_widths


class Command(BaseCommand):
    help = (
        "Make missing WebP renditions of product images (for images uploaded before "
        "renditions existed, or after PRODUCT_IMAGE_WIDTHS changed). Safe to run again."
    )

    def handle(self, *args, **options):
        made = failed = 0
        for image in ProductImage.objects.order_by("created_at").iterator():
            if not missing_widths(image):
                continue
            try:
                made += make_renditions(image.id)
            except STORAGE_ERRORS as exc:
                failed += 1
                self.stderr.write(f"{image.id}: {type(exc).__name__}")
        self.stdout.write(f"Renditions made: {made}; images that failed: {failed}.")
