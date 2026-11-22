import uuid

from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from backend.apps.organizations.models import Organization
from backend.apps.security.ratelimit import client_ip, parse_rate
from backend.apps.stores.models import Store


class ParseRateTests(SimpleTestCase):
    def test_accepts_the_drf_style_formats(self):
        self.assertEqual(parse_rate("10/min"), (10, 60))
        self.assertEqual(parse_rate("5/s"), (5, 1))
        self.assertEqual(parse_rate("1000/hour"), (1000, 3600))
        self.assertEqual(parse_rate("2/day"), (2, 86400))

    def test_rejects_invalid_rates(self):
        for rate in ("ten/min", "10", "10/week", ""):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                parse_rate(rate)


class ClientIpTests(SimpleTestCase):
    def request(self, forwarded=None, remote="10.0.0.2"):
        extra = {"REMOTE_ADDR": remote}
        if forwarded is not None:
            extra["HTTP_X_FORWARDED_FOR"] = forwarded
        return RequestFactory().get("/", **extra)

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_behind_nginx_the_address_nginx_saw_is_used(self):
        # The client sent a fake X-Forwarded-For; Nginx appended the real address.
        self.assertEqual(client_ip(self.request("6.6.6.6, 203.0.113.7")), "203.0.113.7")

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_without_a_proxy_forwarded_headers_are_ignored(self):
        self.assertEqual(client_ip(self.request("6.6.6.6")), "10.0.0.2")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_falls_back_to_the_socket_address(self):
        self.assertEqual(client_ip(self.request()), "10.0.0.2")


@override_settings(
    TRUSTED_PROXY_COUNT=1,
    RATE_LIMITS={"storefront_write": "3/min", "checkout": "2/min", "sensitive": "2/min"},
)
class StorefrontRateLimitTests(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=organization, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"

    def add_item(self, ip):
        return self.client.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(uuid.uuid4()), "quantity": 1},
            content_type="application/json",
            HTTP_X_FORWARDED_FOR=ip,
        )

    def test_cart_writes_are_limited_per_client(self):
        statuses = [self.add_item("203.0.113.1").status_code for _ in range(4)]

        self.assertNotIn(429, statuses[:3])
        self.assertEqual(statuses[3], 429)
        blocked = self.add_item("203.0.113.1")
        self.assertEqual(blocked.json()["code"], "rate_limited")
        self.assertGreater(int(blocked["Retry-After"]), 0)

    def test_other_clients_keep_their_own_limit(self):
        for _ in range(4):
            self.add_item("203.0.113.1")
        self.assertNotEqual(self.add_item("198.51.100.9").status_code, 429)

    def test_reads_are_not_limited(self):
        for _ in range(5):
            response = self.client.get(f"{self.base}/cart/", HTTP_X_FORWARDED_FOR="203.0.113.1")
            self.assertEqual(response.status_code, 200)

    def test_checkout_has_a_stricter_limit(self):
        def checkout():
            return self.client.post(
                f"{self.base}/checkout/",
                {},
                content_type="application/json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
                HTTP_X_FORWARDED_FOR="203.0.113.5",
            )

        statuses = [checkout().status_code for _ in range(3)]
        self.assertNotIn(429, statuses[:2])
        self.assertEqual(statuses[2], 429)

    def test_invitation_acceptance_is_limited(self):
        from backend.apps.accounts.models import User

        self.client.force_login(User.objects.create_user(email="u@example.com", password="x"))

        def accept():
            return self.client.post(
                "/api/v1/organizations/invitations/accept/",
                {"token": "guess"},
                content_type="application/json",
                HTTP_X_FORWARDED_FOR="203.0.113.8",
            )

        statuses = [accept().status_code for _ in range(3)]
        self.assertNotIn(429, statuses[:2])
        self.assertEqual(statuses[2], 429)
