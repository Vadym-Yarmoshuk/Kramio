import io
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


def jpeg_with_gps_and_rotation() -> bytes:
    image = Image.new("RGB", (40, 20), "red")  # wide; EXIF says "rotate 90°"
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 CW
    exif[0x010F] = "PhoneMaker"  # Make
    exif.get_ifd(0x8825)[2] = (52.0, 13.0, 0.0)  # GPSLatitude
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


class ImageMetadataTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(email="owner@example.com", password="x")
        org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(organization=org, user=user, role="owner", status="active")
        self.store = Store.objects.create(organization=org, name="Shop", slug="shop")
        self.product = Product.objects.create(
            organization=org, store=self.store, name="Mug", slug="mug", created_by=user
        )
        self.client = APIClient()
        self.client.force_authenticate(user=user)
        session = self.client.session
        session["active_organization_id"] = str(org.id)
        session.save()

    def stored_bytes(self, url):
        original = jpeg_with_gps_and_rotation()
        self.assertTrue(Image.open(io.BytesIO(original)).getexif())  # the test file has EXIF
        with (
            mock.patch("backend.apps.catalog.image_api.upload_private_object") as product_upload,
            mock.patch("backend.apps.stores.api.upload_private_object") as logo_upload,
        ):
            response = self.client.post(
                url,
                {"image": SimpleUploadedFile("photo.jpg", original, "image/jpeg")},
                format="multipart",
            )
        self.assertIn(response.status_code, (200, 201), response.content)
        upload = product_upload if product_upload.called else logo_upload
        stored = upload.call_args.kwargs["file"]
        stored.seek(0)
        return response, stored.read()

    def test_product_images_lose_exif_and_keep_their_orientation(self):
        response, data = self.stored_bytes(f"/api/v1/products/{self.product.id}/images/")

        image = Image.open(io.BytesIO(data))
        self.assertEqual(dict(image.getexif()), {})
        self.assertEqual(image.size, (20, 40))  # rotation applied to the pixels
        self.assertEqual((response.json()["width"], response.json()["height"]), (20, 40))
        self.assertEqual(response.json()["size_bytes"], len(data))

    def test_store_logos_lose_exif_too(self):
        _, data = self.stored_bytes(f"/api/v1/stores/{self.store.id}/logo/")
        self.assertEqual(dict(Image.open(io.BytesIO(data)).getexif()), {})
