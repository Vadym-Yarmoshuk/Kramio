"""The storefront has its own host: links to it use STOREFRONT_BASE_URL."""

import uuid
from types import SimpleNamespace

from django.test import TestCase, override_settings

from backend.apps.checkout.services import order_page_url
from backend.apps.organizations.tests.test_membership_permissions import Role, TenantFixtureMixin


@override_settings(
    APP_BASE_URL="https://app.example.com", STOREFRONT_BASE_URL="https://shop.example.com"
)
class StorefrontHostTests(TenantFixtureMixin, TestCase):
    def test_store_api_links_to_the_storefront_host(self):
        self.login(self.user(Role.VIEWER), self.org)

        stores = self.client.get("/api/v1/stores/").json()

        self.assertEqual(
            stores[0]["storefront_url"], f"https://shop.example.com/store/{self.store.id}/"
        )

    def test_buyer_order_page_is_on_the_storefront_host(self):
        order = SimpleNamespace(id=uuid.uuid4(), store_id=self.store.id)

        url = order_page_url(order)

        self.assertTrue(
            url.startswith(
                f"https://shop.example.com/store/{self.store.id}/order/{order.id}#token="
            )
        )
