"""The buyer's own data (GDPR, plan U2.13b): download it, delete the account."""

import json
from urllib.parse import parse_qs, urlparse

from backend.apps.buyers import oidc
from backend.apps.buyers.models import BuyerAccount, BuyerAddress
from backend.apps.buyers.tests import test_buyers
from backend.apps.carts.models import Cart
from backend.apps.checkout.tests.test_checkout import ADDRESS
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class OwnDataTests(test_buyers.BuyerTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()
        self.account = BuyerAccount.objects.get()
        BuyerAddress.objects.create(
            organization=self.store.organization, buyer=self.account, **ADDRESS
        )
        other_org = Organization.objects.create(name="Other", slug="other-org", status="active")
        self.other = Store.objects.create(
            organization=other_org, name="Other", slug="other", status=Store.Status.ACTIVE
        )
        BuyerAddress.objects.create(
            organization=other_org, buyer=self.account, **{**ADDRESS, "city": "Gdańsk"}
        )
        self.add(self.variant, 1)
        placed = self.place()
        self.assertEqual(placed.status_code, 201, placed.content)
        self.order = Order.objects.get(pk=placed.json()["order"]["id"])

    def delete(self):
        return self.client.post(f"{self.base}/account/delete/", **self.csrf)

    def test_the_buyer_downloads_the_account_and_this_stores_data(self):
        response = self.client.get(f"{self.base}/account/export/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        data = json.loads(response.content)
        self.assertEqual(data["account"]["email"], "anna@example.com")
        self.assertEqual([a["city"] for a in data["saved_addresses"]], [ADDRESS["city"]])
        self.assertEqual([o["number"] for o in data["orders"]], [self.order.number])

    def test_the_export_needs_a_signed_in_buyer(self):
        self.client.post(f"{self.base}/account/logout/", **self.csrf)

        self.assertEqual(self.client.get(f"{self.base}/account/export/").status_code, 401)

    def test_deleting_removes_the_account_everywhere_and_keeps_the_stores_orders(self):
        response = self.delete()

        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(BuyerAccount.objects.exists())
        self.assertFalse(BuyerAddress.objects.exists())  # in every organization
        self.assertFalse(Cart.objects.filter(buyer_account__isnull=False).exists())
        self.order.refresh_from_db()
        self.assertIsNone(self.order.buyer_account)
        self.assertTrue(Customer.objects.filter(pk=self.order.customer_id).exists())
        # Signed out here; Keycloak asks to confirm deleting the sign-in account.
        self.assertNotIn(oidc.SESSION_BUYER, self.client.session)
        self.assertNotIn(oidc.SESSION_ID_TOKEN, self.client.session)
        self.assertIsNone(self.client.get(f"{self.base}/account/").json()["account"])
        query = parse_qs(urlparse(response.json()["delete_url"]).query)
        self.assertEqual(query["kc_action"], ["delete_account"])
        self.assertEqual(query["client_id"], ["kramio-storefront"])

    def test_deleting_needs_the_csrf_token(self):
        response = self.client.post(f"{self.base}/account/delete/")

        self.assertEqual(response.status_code, 403)
        self.assertTrue(BuyerAccount.objects.exists())

    def test_keycloak_returns_and_the_store_shows_the_result(self):
        for status, result in (("success", "deleted"), ("cancelled", "signin_kept")):
            with self.subTest(status=status):
                if not BuyerAccount.objects.exists():
                    self.sign_in()
                state = parse_qs(urlparse(self.delete().json()["delete_url"]).query)["state"][0]

                back = self.client.get(
                    "/api/v1/storefront/auth/callback/",
                    {"state": state, "kc_action_status": status, "code": "good-code"},
                )

                self.assertEqual(
                    back["Location"],
                    f"http://shop.test/store/{self.store.id}/account?account={result}",
                )
                # The deletion flow never signs anybody in, even with a code.
                self.assertIsNone(self.client.get(f"{self.base}/account/").json()["account"])

    def test_a_forged_state_goes_nowhere(self):
        self.delete()

        back = self.client.get(
            "/api/v1/storefront/auth/callback/", {"state": "forged", "kc_action_status": "success"}
        )

        self.assertEqual(back["Location"], "http://shop.test/")
        self.assertEqual(Order.objects.filter(buyer_account__isnull=False).count(), 0)

    def test_a_deletion_flow_can_never_sign_in(self):
        session = {}
        url = oidc.start(session, store_id=str(self.store.id), next_path="", delete=True)
        state = parse_qs(urlparse(url).query)["state"][0]

        with self.assertRaises(oidc.SignInError):
            oidc.finish(session, code="good-code", state=state)
