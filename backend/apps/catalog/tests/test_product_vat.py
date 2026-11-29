from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class ProductVatRateTests(TestCase):
    def setUp(self):
        owner = User.objects.create_user(email="owner@example.com", password="x")
        org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=org, user=owner, role=Membership.Role.OWNER, status="active"
        )
        store = Store.objects.create(organization=org, name="Sklep", slug="sklep")
        self.product = Product.objects.create(
            organization=org, store=store, name="Book", slug="book", created_by=owner
        )
        self.url = f"/api/v1/products/{self.product.id}/"
        self.client = APIClient()
        self.client.force_authenticate(user=owner)
        session = self.client.session
        session["active_organization_id"] = str(org.id)
        session.save()

    def test_new_products_use_the_store_rate(self):
        self.assertIsNone(self.client.get(self.url).data["vat_rate_percent"])

    def test_rate_can_be_set_and_cleared(self):
        response = self.client.patch(self.url, {"vat_rate_percent": "8"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["vat_rate_percent"], "8.00")

        response = self.client.patch(self.url, {"vat_rate_percent": None}, format="json")
        self.assertIsNone(response.data["vat_rate_percent"])
        self.product.refresh_from_db()
        self.assertIsNone(self.product.vat_rate_percent)

    def test_rate_must_be_below_100(self):
        for value in ("100", "-1"):
            with self.subTest(value=value):
                response = self.client.patch(self.url, {"vat_rate_percent": value}, format="json")
                self.assertEqual(response.status_code, 400)
        self.product.refresh_from_db()
        self.assertIsNone(self.product.vat_rate_percent)

    def test_zero_is_a_rate_not_the_store_default(self):
        response = self.client.patch(self.url, {"vat_rate_percent": "0"}, format="json")

        self.assertEqual(response.data["vat_rate_percent"], "0.00")
        self.product.refresh_from_db()
        self.assertEqual(self.product.vat_rate_percent, Decimal("0"))
