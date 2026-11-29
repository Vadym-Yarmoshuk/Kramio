"""Buyer accounts. No network: the token and userinfo calls to Keycloak are mocked."""

from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.test import Client, TestCase, override_settings

from backend.apps.buyers import oidc
from backend.apps.buyers.models import BuyerAccount
from backend.apps.checkout.tests import test_checkout
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class FakeKeycloak:
    """The buyer realm's token and userinfo endpoints."""

    def __init__(self, **claims):
        self.claims = {
            "sub": "buyer-1",
            "email": "Anna@Example.com",
            "email_verified": True,
            "given_name": "Anna",
            "family_name": "Nowak",
            **claims,
        }
        self.token_requests = []

    def post(self, url, data=None, timeout=None):
        self.token_requests.append(data)
        if data.get("code") != "good-code":
            return mock.Mock(status_code=400)
        return mock.Mock(
            status_code=200, json=lambda: {"access_token": "access", "id_token": "id-token"}
        )

    def get(self, url, headers=None, timeout=None):
        return mock.Mock(status_code=200, json=lambda: self.claims)


@override_settings(
    CHECKOUT_FAKE_PAYMENTS=True,
    BUYER_ACCOUNTS_ENABLED=True,
    STOREFRONT_BASE_URL="http://shop.test",
)
class BuyerTestCase(TestCase):
    # The checkout tests' store and helpers (the module, not the class: pytest would run
    # the checkout tests again).
    setUp_checkout = test_checkout.CheckoutTests.setUp
    make_variant = test_checkout.CheckoutTests.make_variant
    add = test_checkout.CheckoutTests.add
    payload = test_checkout.CheckoutTests.payload
    place = test_checkout.CheckoutTests.place

    def setUp(self):
        self.setUp_checkout()
        self.keycloak = FakeKeycloak()
        patcher = mock.patch.multiple(
            "backend.apps.buyers.oidc.requests", post=self.keycloak.post, get=self.keycloak.get
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def sign_in(self, client=None, next_path="", code="good-code"):
        client = client or self.client
        start = client.get(f"{self.base}/account/login/", {"next": next_path})
        state = parse_qs(urlparse(start["Location"]).query)["state"][0]
        return client.get("/api/v1/storefront/auth/callback/", {"code": code, "state": state})


class SignInTests(BuyerTestCase):
    def test_sign_in_sends_the_buyer_to_the_buyer_realm_with_pkce(self):
        response = self.client.get(f"{self.base}/account/login/", {"mode": "register"})

        url = urlparse(response["Location"])
        query = parse_qs(url.query)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            url.path.endswith("/realms/kramio-buyers/protocol/openid-connect/registrations")
        )
        self.assertEqual(query["client_id"], ["kramio-storefront"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(
            query["redirect_uri"], ["http://shop.test/api/v1/storefront/auth/callback/"]
        )

    def test_callback_signs_the_buyer_in_and_goes_back(self):
        response = self.sign_in(next_path=f"/store/{self.store.id}/checkout")

        self.assertEqual(response["Location"], f"http://shop.test/store/{self.store.id}/checkout")
        account = BuyerAccount.objects.get()
        self.assertEqual((account.subject, account.email), ("buyer-1", "anna@example.com"))
        self.assertTrue(account.email_verified)
        state = self.client.get(f"{self.base}/account/").json()
        self.assertEqual(state["account"]["first_name"], "Anna")
        verifier = self.keycloak.token_requests[0]["code_verifier"]
        self.assertGreaterEqual(len(verifier), 43)

    def test_wrong_state_or_code_does_not_sign_in(self):
        self.client.get(f"{self.base}/account/login/")
        wrong_state = self.client.get(
            "/api/v1/storefront/auth/callback/", {"code": "good-code", "state": "forged"}
        )
        bad_code = self.sign_in(code="bad-code")

        failed = f"http://shop.test/store/{self.store.id}/account?signin=failed"
        self.assertEqual(wrong_state["Location"], failed)
        self.assertEqual(bad_code["Location"], failed)
        self.assertFalse(BuyerAccount.objects.exists())
        self.assertIsNone(self.client.get(f"{self.base}/account/").json()["account"])

    def test_return_path_never_leaves_the_storefront(self):
        for target in ("https://evil.example/", "//evil.example/", "/store//evil", "/admin/"):
            with self.subTest(target=target):
                client = Client()
                self.assertEqual(
                    self.sign_in(client, next_path=target)["Location"],
                    f"http://shop.test/store/{self.store.id}/account",
                )

    def test_session_key_changes_on_sign_in(self):
        self.client.get(f"{self.base}/account/login/")
        before = self.client.session.session_key
        state = self.client.session[oidc.SESSION_FLOW]["state"]

        self.client.get("/api/v1/storefront/auth/callback/", {"code": "good-code", "state": state})

        self.assertNotEqual(self.client.session.session_key, before)

    def test_sign_out_forgets_the_buyer_and_ends_the_keycloak_session(self):
        self.sign_in()
        csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

        response = self.client.post(f"{self.base}/account/logout/", **csrf)

        logout = urlparse(response.json()["logout_url"])
        self.assertIn("id_token_hint=id-token", logout.query)
        self.assertIsNone(self.client.get(f"{self.base}/account/").json()["account"])

    def test_sign_out_needs_csrf(self):
        self.sign_in()
        self.assertEqual(self.client.post(f"{self.base}/account/logout/").status_code, 403)

    @override_settings(BUYER_ACCOUNTS_ENABLED=False)
    def test_switched_off_accounts_answer_404(self):
        self.assertEqual(self.client.get(f"{self.base}/account/login/").status_code, 404)
        self.assertFalse(self.client.get(f"{self.base}/account/").json()["enabled"])


class OrderHistoryTests(BuyerTestCase):
    def order(self, client=None, email="anna@example.com"):
        self.add(self.variant)
        response = self.place(email=email)
        self.assertEqual(response.status_code, 201, response.content)
        return Order.objects.get(pk=response.json()["order"]["id"])

    def orders(self):
        return self.client.get(f"{self.base}/account/orders/")

    def test_signed_in_orders_are_linked_and_listed_with_their_page_token(self):
        self.sign_in()

        order = self.order(email="other@example.com")
        listed = self.orders().json()

        self.assertEqual(order.buyer_account.subject, "buyer-1")
        self.assertEqual([row["number"] for row in listed], [order.number])
        page = self.client.get(
            f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=listed[0]["access_token"]
        )
        self.assertEqual(page.status_code, 200)

    def test_guest_orders_with_the_verified_email_are_listed(self):
        guest = self.order()  # placed before signing in

        self.sign_in()

        self.assertEqual([row["id"] for row in self.orders().json()], [str(guest.id)])

    def test_guest_orders_need_a_verified_email(self):
        self.order()
        self.keycloak.claims["email_verified"] = False

        self.sign_in()

        self.assertEqual(self.orders().json(), [])

    def test_only_this_stores_orders(self):
        self.sign_in()
        self.order()
        other_org = Organization.objects.create(name="Other", slug="other-org", status="active")
        other = Store.objects.create(
            organization=other_org, name="Other", slug="other", status=Store.Status.ACTIVE
        )

        response = self.client.get(f"/api/v1/storefront/stores/{other.id}/account/orders/")

        self.assertEqual(response.json(), [])

    def test_orders_need_a_signed_in_buyer(self):
        self.order()
        self.assertEqual(self.orders().status_code, 401)
