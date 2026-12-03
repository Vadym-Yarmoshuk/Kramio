"""Buyer sign-in for a store on its own domain (plan U3.12): the flow runs on the
platform's storefront host and comes back with a one-time handoff token."""

from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from backend.apps.buyers import oidc
from backend.apps.buyers.tests import test_buyers
from backend.apps.domains import services as domains
from backend.apps.domains.models import StoreDomain

DOMAIN = "sklep.example.com"


class DomainSignInTests(test_buyers.BuyerTestCase):
    def setUp(self):
        super().setUp()
        StoreDomain.objects.create(
            organization=self.store.organization,
            store=self.store,
            hostname=DOMAIN,
            token="token",
            status=StoreDomain.Status.VERIFIED,
            pending_since=timezone.now(),
            verified_at=timezone.now(),
        )
        domains.forget(DOMAIN, self.store.id)
        self.shop = Client(HTTP_HOST=DOMAIN)  # the store's domain
        self.platform = Client()  # the platform's storefront host

    def callback(self, start, code="good-code"):
        state = parse_qs(urlparse(start["Location"]).query)["state"][0]
        return self.platform.get(
            "/api/v1/storefront/auth/callback/", {"code": code, "state": state}
        )

    def sign_in_on_domain(self, next_path="/checkout"):
        login = self.shop.get(f"{self.base}/account/login/", {"next": next_path})
        start = self.platform.get(login["Location"])
        return login, self.callback(start)

    def test_sign_in_moves_through_the_platform_and_back_to_the_domain(self):
        login, back = self.sign_in_on_domain()

        self.assertTrue(
            login["Location"].startswith(
                f"http://shop.test/api/v1/storefront/stores/{self.store.id}/account/login/?"
            )
        )
        self.assertTrue(back["Location"].startswith(f"http://{DOMAIN}{oidc.HANDOFF_PATH}?token="))
        # The platform host keeps nobody signed in: only the domain gets the buyer.
        self.assertIsNone(self.platform.get(f"{self.base}/account/").json()["account"])

        arrived = self.shop.get(back["Location"].removeprefix(f"http://{DOMAIN}"))

        self.assertEqual(arrived["Location"], "/checkout")
        self.assertEqual(arrived["Cache-Control"], "no-store")
        account = self.shop.get(f"{self.base}/account/").json()["account"]
        self.assertEqual(account["email"], "anna@example.com")

    def test_a_handoff_token_works_once_and_only_on_its_domain(self):
        _, back = self.sign_in_on_domain()
        path = back["Location"].removeprefix(f"http://{DOMAIN}")
        other_store = self.make_other_store_domain("inny.example.com")

        stranger = Client(HTTP_HOST="inny.example.com").get(path)
        first = self.shop.get(path)
        second = Client(HTTP_HOST=DOMAIN).get(path)

        self.assertEqual(stranger["Location"], "/account?signin=failed")
        self.assertIsNotNone(other_store)
        # The stranger's try used the token up: one use, even a failed one.
        self.assertEqual(first["Location"], "/account?signin=failed")
        self.assertEqual(second["Location"], "/account?signin=failed")

    def test_the_token_is_one_use(self):
        _, back = self.sign_in_on_domain()
        path = back["Location"].removeprefix(f"http://{DOMAIN}")

        first = self.shop.get(path)
        replay = Client(HTTP_HOST=DOMAIN).get(path)

        self.assertEqual(first["Location"], "/checkout")
        self.assertEqual(replay["Location"], "/account?signin=failed")

    def test_an_expired_token_does_not_sign_in(self):
        _, back = self.sign_in_on_domain()
        cache.clear()

        arrived = self.shop.get(back["Location"].removeprefix(f"http://{DOMAIN}"))

        self.assertEqual(arrived["Location"], "/account?signin=failed")
        self.assertIsNone(self.shop.get(f"{self.base}/account/").json()["account"])

    def test_the_handoff_exists_only_on_store_domains(self):
        response = self.platform.get(oidc.HANDOFF_PATH, {"token": "x"})

        self.assertEqual(response.status_code, 404)

    def test_paths_back_stay_on_the_domain(self):
        for wrong in ("https://evil.example.com/", "//evil.example.com", "/api/v1/stores/"):
            with self.subTest(next=wrong):
                self.assertEqual(oidc.safe_next(wrong, str(self.store.id), DOMAIN), "/account")
        self.assertEqual(
            oidc.safe_next("/product/beans", str(self.store.id), DOMAIN), "/product/beans"
        )

    def test_a_failed_sign_in_goes_back_to_the_domain(self):
        login = self.shop.get(f"{self.base}/account/login/", {"next": "/checkout"})
        back = self.callback(self.platform.get(login["Location"]), code="bad-code")

        self.assertEqual(back["Location"], f"http://{DOMAIN}/checkout?signin=failed")

    def test_without_an_active_domain_the_buyer_stays_on_the_platform(self):
        login = self.shop.get(f"{self.base}/account/login/", {"next": "/checkout"})
        start = self.platform.get(login["Location"])
        StoreDomain.objects.update(status=StoreDomain.Status.PENDING)
        domains.forget(DOMAIN, self.store.id)

        back = self.callback(start)

        self.assertEqual(back["Location"], f"http://shop.test/store/{self.store.id}/account")
        self.assertIsNotNone(self.platform.get(f"{self.base}/account/").json()["account"])

    def test_account_deletion_on_the_domain_relays_to_the_platform(self):
        _, back = self.sign_in_on_domain()
        self.shop.get(back["Location"].removeprefix(f"http://{DOMAIN}"))

        deleted = self.shop.post(f"{self.base}/account/delete/").json()
        relay = urlparse(deleted["delete_url"])
        start = self.platform.get(f"{relay.path}?{relay.query}")
        replay = self.platform.get(f"{relay.path}?{relay.query}")
        state = parse_qs(urlparse(start["Location"]).query)["state"][0]
        done = self.platform.get(
            "/api/v1/storefront/auth/callback/", {"state": state, "kc_action_status": "success"}
        )

        self.assertEqual(f"{relay.scheme}://{relay.netloc}", "http://shop.test")
        self.assertIn("kc_action=delete_account", start["Location"])
        self.assertEqual(replay["Location"], "http://shop.test/")
        self.assertEqual(done["Location"], f"http://{DOMAIN}/account?account=deleted")
        self.assertIsNone(self.shop.get(f"{self.base}/account/").json()["account"])

    def make_other_store_domain(self, hostname):
        from backend.apps.stores.models import Store

        store = Store.objects.create(
            organization=self.store.organization, name="Other", slug="other", status="active"
        )
        StoreDomain.objects.create(
            organization=store.organization,
            store=store,
            hostname=hostname,
            token="token",
            status=StoreDomain.Status.VERIFIED,
            pending_since=timezone.now(),
        )
        domains.forget(hostname, store.id)
        return store

    def test_a_token_for_the_old_domain_does_not_work_on_the_new_one(self):
        _, back = self.sign_in_on_domain()
        StoreDomain.objects.update(hostname="nowy.example.com")
        domains.forget(DOMAIN, self.store.id)
        domains.forget("nowy.example.com", self.store.id)

        arrived = Client(HTTP_HOST="nowy.example.com").get(
            back["Location"].removeprefix(f"http://{DOMAIN}")
        )

        self.assertEqual(arrived["Location"], "/account?signin=failed")
