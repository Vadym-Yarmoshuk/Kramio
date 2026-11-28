import io
from contextlib import ExitStack
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from backend.apps.catalog.models import Product, ProductImage
from backend.apps.catalog.renditions import make_renditions, pick
from backend.apps.events.models import OutboxEvent
from backend.apps.organizations.tests.test_membership_permissions import Role, TenantFixtureMixin


def png(width, height) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (120, 80, 40)).save(buffer, format="PNG")
    return buffer.getvalue()


class FakeBody:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data

    def iter_chunks(self, chunk_size):
        yield self.data

    def close(self):
        pass


class FakeStorage:
    """Object storage in memory, in place of RustFS."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.on_upload = None

    def upload(self, *, key, file, content_type):
        file.seek(0)
        self.objects[key] = (file.read(), content_type)
        if self.on_upload:
            self.on_upload(key)

    def get(self, key):
        return {"Body": FakeBody(self.objects[key][0])}

    def delete(self, key):
        self.objects.pop(key, None)


class RenditionTests(TenantFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.storage = FakeStorage()
        stack = ExitStack()
        self.addCleanup(stack.close)
        for module in ("renditions", "image_api"):
            stack.enter_context(
                mock.patch(
                    f"backend.apps.catalog.{module}.upload_private_object", self.storage.upload
                )
            )
            stack.enter_context(
                mock.patch(
                    f"backend.apps.catalog.{module}.delete_private_object", self.storage.delete
                )
            )
        stack.enter_context(
            mock.patch("backend.apps.catalog.renditions.get_private_object", self.storage.get)
        )
        stack.enter_context(
            mock.patch("backend.apps.catalog.media.get_private_object", self.storage.get)
        )
        self.product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Mug",
            slug="mug",
            status=Product.Status.ACTIVE,
            created_by=self.user(Role.OWNER),
        )

    def stored_image(self, width=1000, height=500):
        key = f"organizations/{self.org.id}/products/{self.product.id}/original.png"
        self.storage.objects[key] = (png(width, height), "image/png")
        return ProductImage.objects.create(
            organization=self.org,
            product=self.product,
            storage_key=key,
            original_filename="mug.png",
            content_type="image/png",
            size_bytes=len(self.storage.objects[key][0]),
            width=width,
            height=height,
            created_by=self.user(Role.OWNER),
        )

    def test_webp_renditions_for_smaller_widths_only(self):
        image = self.stored_image(width=1000, height=500)

        self.assertEqual(make_renditions(image.id), 2)  # 320 and 640; no upscaling to 1280

        image.refresh_from_db()
        self.assertEqual(sorted(image.renditions), ["320", "640"])
        small = image.renditions["320"]
        self.assertEqual((small["width"], small["height"]), (320, 160))
        data, content_type = self.storage.objects[small["key"]]
        self.assertEqual(content_type, "image/webp")
        self.assertEqual(Image.open(io.BytesIO(data)).format, "WEBP")
        self.assertEqual(small["size"], len(data))

    def test_making_renditions_again_does_nothing(self):
        image = self.stored_image()
        make_renditions(image.id)
        uploads = len(self.storage.objects)

        self.assertEqual(make_renditions(image.id), 0)
        self.assertEqual(len(self.storage.objects), uploads)

    def test_pick_the_smallest_rendition_that_is_wide_enough(self):
        image = self.stored_image(width=1000)
        make_renditions(image.id)
        image.refresh_from_db()

        self.assertEqual(pick(image, 200)["width"], 320)
        self.assertEqual(pick(image, 640)["width"], 640)
        self.assertIsNone(pick(image, 900))  # the original is the right size

    def test_storefront_serves_a_rendition_for_w(self):
        image = self.stored_image()
        make_renditions(image.id)
        url = f"/api/v1/storefront/stores/{self.store.id}/images/{image.id}/"

        small = self.client.get(url, {"w": 300})
        original = self.client.get(url)

        self.assertEqual(small.status_code, 200)
        self.assertEqual(small["Content-Type"], "image/webp")
        self.assertEqual(small["ETag"], f'"{image.id.hex}-w320"')
        self.assertEqual(original["Content-Type"], "image/png")
        self.assertEqual(original["ETag"], f'"{image.id.hex}"')
        for bad in ("abc", "0", "99999"):
            self.assertEqual(self.client.get(url, {"w": bad}).status_code, 400)

    def test_upload_records_the_event_and_delete_removes_every_file(self):
        self.login(self.user(Role.OWNER), self.org)
        upload = SimpleUploadedFile("mug.png", png(900, 900), content_type="image/png")

        response = self.client.post(
            f"/api/v1/products/{self.product.id}/images/", {"image": upload}
        )

        self.assertEqual(response.status_code, 201, response.content)
        image = ProductImage.objects.get(id=response.json()["id"])
        self.assertTrue(
            OutboxEvent.objects.filter(
                event_type="product_image.uploaded", aggregate_id=image.id
            ).exists()
        )
        make_renditions(image.id)  # what the handler does
        self.assertEqual(len(self.storage.objects), 3)  # original, 320, 640

        self.assertEqual(
            self.client.delete(f"/api/v1/products/images/{image.id}/").status_code, 204
        )
        self.assertEqual(self.storage.objects, {})

    def test_no_files_are_left_when_the_image_is_deleted_meanwhile(self):
        image = self.stored_image()
        original_key = image.storage_key

        def delete_image_during_work(key):
            if key.endswith("-w320.webp"):
                ProductImage.objects.filter(id=image.id).delete()

        self.storage.on_upload = delete_image_during_work

        self.assertEqual(make_renditions(image.id), 0)
        self.assertEqual(list(self.storage.objects), [original_key])
