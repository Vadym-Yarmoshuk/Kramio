import io
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.checkout.models import ShippingMethod
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


def png_upload(name="logo.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (20, 10), "#3157d5").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class FakeBody:
    def __init__(self, data):
        self.data = data

    def iter_chunks(self, chunk_size):
        yield self.data

    def close(self):
        pass


class StoreSettingsApiTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.org, name="Sklep", slug="sklep", status=Store.Status.ACTIVE
        )
        self.client = APIClient()
        self.login(Membership.Role.MANAGER)
        self.base = f"/api/v1/stores/{self.store.id}"

    def login(self, role):
        user, _ = User.objects.get_or_create(email=f"{role}@example.com")
        Membership.objects.get_or_create(
            organization=self.org, user=user, defaults={"role": role, "status": "active"}
        )
        self.client.force_authenticate(user=user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def test_new_store_gets_default_settings_and_shipping_methods(self):
        settings_data = self.client.get(f"{self.base}/checkout-settings/").data
        self.assertEqual(settings_data["vat_rate_percent"], "23.00")
        self.assertEqual(settings_data["shipping_countries"], ["PL"])
        methods = self.client.get(f"{self.base}/shipping-methods/").data
        self.assertEqual([method["code"] for method in methods], ["courier", "parcel_locker"])

    def test_settings_are_validated_and_normalized(self):
        response = self.client.patch(
            f"{self.base}/checkout-settings/",
            {
                "vat_rate_percent": "8",
                "shipping_countries": ["pl", "de", "PL"],
                "withdrawal_days": 30,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["shipping_countries"], ["DE", "PL"])
        self.assertEqual(response.data["vat_rate_percent"], "8.00")

        for payload, field in (
            ({"shipping_countries": ["POL"]}, "shipping_countries"),
            ({"vat_rate_percent": "120"}, "vat_rate_percent"),
            ({"bank_transfer_enabled": True, "bank_account": " "}, "bank_account"),
        ):
            with self.subTest(field=field):
                response = self.client.patch(
                    f"{self.base}/checkout-settings/", payload, format="json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)

    def test_only_writer_roles_change_settings_and_other_tenants_are_hidden(self):
        self.login(Membership.Role.VIEWER)
        self.assertEqual(self.client.get(f"{self.base}/checkout-settings/").status_code, 200)
        response = self.client.patch(
            f"{self.base}/checkout-settings/", {"withdrawal_days": 30}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post(f"{self.base}/shipping-methods/", {}).status_code, 403)

        other_org = Organization.objects.create(name="Other", slug="other", status="active")
        foreign = Store.objects.create(organization=other_org, name="X", slug="x")
        self.login(Membership.Role.OWNER)
        self.assertEqual(
            self.client.get(f"/api/v1/stores/{foreign.id}/checkout-settings/").status_code, 404
        )

    def test_shipping_method_crud(self):
        response = self.client.post(
            f"{self.base}/shipping-methods/",
            {"name": "Odbiór osobisty", "price": "0.00"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["code"], "odbior_osobisty")
        method_id = response.data["id"]

        duplicate = self.client.post(
            f"{self.base}/shipping-methods/",
            {"code": "odbior_osobisty", "name": "Copy", "price": "1.00"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)
        negative = self.client.post(
            f"{self.base}/shipping-methods/", {"name": "Bad", "price": "-1"}, format="json"
        )
        self.assertEqual(negative.status_code, 400)

        response = self.client.patch(
            f"{self.base}/shipping-methods/{method_id}/",
            {"price": "5.00", "is_active": False},
            format="json",
        )
        self.assertEqual(response.data["price"], "5.00")
        self.assertFalse(response.data["is_active"])
        self.assertEqual(
            self.client.delete(f"{self.base}/shipping-methods/{method_id}/").status_code, 204
        )
        self.assertFalse(ShippingMethod.objects.filter(id=method_id).exists())

    def test_branding_fields_are_validated(self):
        response = self.client.patch(
            f"{self.base}/",
            {"primary_color": "#a1b2c3", "tagline": "Kawa i herbata"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["primary_color"], "#A1B2C3")
        response = self.client.patch(f"{self.base}/", {"primary_color": "blue"}, format="json")
        self.assertEqual(response.status_code, 400)

        public = APIClient().get(f"/api/v1/storefront/stores/{self.store.id}/").json()
        self.assertEqual(public["tagline"], "Kawa i herbata")
        self.assertEqual(public["primary_color"], "#A1B2C3")
        self.assertIsNone(public["logo_url"])

    @patch("backend.apps.stores.api.delete_private_object")
    @patch("backend.apps.stores.api.upload_private_object")
    @patch("backend.apps.catalog.media.get_private_object")
    def test_logo_upload_replace_public_stream_and_delete(self, get_object, upload, delete):
        get_object.return_value = {"Body": FakeBody(b"\x89PNG")}

        response = self.client.post(
            f"{self.base}/logo/", {"image": png_upload()}, format="multipart"
        )
        self.assertEqual(response.status_code, 200, response.data)
        first_key = upload.call_args.kwargs["key"]
        self.assertIn(f"/stores/{self.store.id}/branding/logo-", first_key)
        logo_url = response.data["logo_url"]
        self.assertTrue(logo_url.startswith(f"/api/v1/storefront/stores/{self.store.id}/logo/?v="))

        public = APIClient()
        logo = public.get(logo_url)
        self.assertEqual(logo.status_code, 200)
        self.assertEqual(b"".join(logo.streaming_content), b"\x89PNG")
        self.assertEqual(logo["Content-Type"], "image/png")
        self.assertEqual(public.get(logo_url, HTTP_IF_NONE_MATCH=logo["ETag"]).status_code, 304)

        # Replacing the logo removes the old object from storage.
        self.client.post(f"{self.base}/logo/", {"image": png_upload()}, format="multipart")
        delete.assert_called_with(first_key)

        response = self.client.delete(f"{self.base}/logo/")
        self.assertIsNone(response.data["logo_url"])
        self.assertEqual(
            public.get(f"/api/v1/storefront/stores/{self.store.id}/logo/").status_code, 404
        )

    def test_logo_rejects_non_images(self):
        fake = SimpleUploadedFile("logo.png", b"not an image", content_type="image/png")
        response = self.client.post(f"{self.base}/logo/", {"image": fake}, format="multipart")
        self.assertEqual(response.status_code, 400)
