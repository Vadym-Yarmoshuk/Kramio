"""Store domains (plan U3.12). No network: DNS answers are set per test."""

from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.domains import services
from backend.apps.domains.models import StoreDomain
from backend.apps.domains.services import DomainError
from backend.apps.events.models import OutboxEvent
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store

PLATFORM = "203.0.113.10"


def fake_dns(txt=None, addresses=None, fail=False):
    """Patch the DNS lookups: TXT values per name and addresses per name."""

    def txt_values(name):
        if fail:
            raise services.dns.LookupFailed("Timeout")
        return set((txt or {}).get(name, ()))

    def lookup(name):
        if fail:
            raise services.dns.LookupFailed("Timeout")
        return set({"shop.platform.test": {PLATFORM}, **(addresses or {})}.get(name, ()))

    return mock.patch.multiple(services.dns, txt_values=txt_values, addresses=lookup)


@override_settings(
    STOREFRONT_BASE_URL="https://shop.platform.test",
    APP_BASE_URL="https://platform.test",
    PLATFORM_HOSTS=["platform.test", "shop.platform.test", "testserver"],
    CUSTOM_DOMAIN_TARGET="",
    DEBUG=False,
)
class DomainTestCase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.org, name="Acme", slug="acme", status=Store.Status.ACTIVE
        )

    def activate(self, store, hostname):
        domain = StoreDomain.objects.create(
            organization=store.organization,
            store=store,
            hostname=hostname,
            token="token",
            status=StoreDomain.Status.VERIFIED,
            pending_since=timezone.now(),
            verified_at=timezone.now(),
            last_checked_at=timezone.now(),
        )
        services.forget(hostname, store.id)
        return domain

    def good_dns(self, domain):
        return fake_dns(
            txt={f"_kramio.{domain.hostname}": {domain.token}},
            addresses={domain.hostname: {PLATFORM}},
        )


class NameTests(DomainTestCase):
    def test_names_are_kept_in_lower_case_ascii(self):
        self.assertEqual(services.normalize(" Shop.Example.COM. "), "shop.example.com")
        self.assertEqual(
            services.normalize("sklep.żółw.pl"), "sklep." + "żółw".encode("idna").decode() + ".pl"
        )

    def test_only_a_public_domain_name_is_accepted(self):
        for value in (
            "",
            "https://shop.example.com",
            "shop.example.com/path",
            "shop.example.com:8443",
            "example",
            "-shop.example.com",
            "192.168.1.10",
            "my-store.localhost",
            "a" * 64 + ".example.com",
        ):
            with self.subTest(value=value), self.assertRaises(DomainError):
                services.normalize(value)

    def test_platform_names_and_their_subdomains_are_refused(self):
        for value in ("shop.platform.test", "evil.platform.test", "x.shop.platform.test"):
            with self.subTest(value=value), self.assertRaises(DomainError):
                services.normalize(value)

    @override_settings(DEBUG=True, PLATFORM_HOSTS=["localhost", "shop.localhost"])
    def test_development_accepts_localhost_names_but_not_the_platform_ones(self):
        self.assertEqual(services.normalize("my-store.localhost"), "my-store.localhost")
        with self.assertRaises(DomainError):
            services.normalize("x.shop.localhost")


class SetDomainTests(DomainTestCase):
    def test_a_new_name_starts_pending_with_its_own_token(self):
        domain = services.set_domain(self.store, "Shop.Example.com")

        self.assertEqual(domain.hostname, "shop.example.com")
        self.assertEqual(domain.status, StoreDomain.Status.PENDING)
        self.assertGreaterEqual(len(domain.token), 32)
        self.assertEqual(services.set_domain(self.store, "shop.example.com").pk, domain.pk)

    def test_another_name_replaces_the_domain_and_the_old_address_stops(self):
        self.activate(self.store, "old.example.com")
        self.assertEqual(services.store_for_host("old.example.com"), str(self.store.id))

        domain = services.set_domain(self.store, "new.example.com")

        self.assertEqual(StoreDomain.objects.get().pk, domain.pk)
        self.assertIsNone(services.store_for_host("old.example.com"))
        self.assertEqual(
            services.store_base_url(self.store.id),
            f"https://shop.platform.test/store/{self.store.id}/",
        )

    def test_a_name_active_in_another_store_cannot_be_added(self):
        other = Store.objects.create(organization=self.org, name="B", slug="b")
        self.activate(other, "shop.example.com")

        with self.assertRaises(DomainError):
            services.set_domain(self.store, "shop.example.com")

    def test_removing_the_domain_brings_the_platform_address_back(self):
        self.activate(self.store, "shop.example.com")
        self.assertEqual(services.store_base_url(self.store.id), "https://shop.example.com/")

        self.assertTrue(services.remove_domain(self.store))

        self.assertIsNone(services.store_for_host("shop.example.com"))
        self.assertIn("/store/", services.store_base_url(self.store.id))


class CheckTests(DomainTestCase):
    def setUp(self):
        super().setUp()
        self.domain = services.set_domain(self.store, "shop.example.com")

    def test_txt_and_addresses_make_the_domain_active(self):
        with self.good_dns(self.domain):
            domain = services.check(self.domain)

        self.assertEqual(domain.status, StoreDomain.Status.VERIFIED)
        self.assertEqual(domain.problem, "")
        self.assertIsNotNone(domain.verified_at)
        self.assertEqual(services.store_for_host("shop.example.com"), str(self.store.id))
        event = OutboxEvent.objects.get(event_type="domain.verified")
        self.assertEqual(event.payload["hostname"], "shop.example.com")

    def test_without_the_txt_record_the_domain_waits(self):
        with fake_dns(addresses={"shop.example.com": {PLATFORM}}):
            domain = services.check(self.domain)

        self.assertEqual(domain.status, StoreDomain.Status.PENDING)
        self.assertEqual(domain.problem, StoreDomain.Problem.TXT_MISSING)
        self.assertIsNone(services.store_for_host("shop.example.com"))

    def test_a_domain_that_points_elsewhere_waits(self):
        with fake_dns(
            txt={"_kramio.shop.example.com": {self.domain.token}},
            addresses={"shop.example.com": {"198.51.100.7"}},
        ):
            domain = services.check(self.domain)

        self.assertEqual(domain.problem, StoreDomain.Problem.NOT_POINTING)
        self.assertEqual(domain.status, StoreDomain.Status.PENDING)

    def test_a_dns_failure_is_reported_and_retried(self):
        with fake_dns(fail=True):
            domain = services.check(self.domain)

        self.assertEqual(domain.problem, StoreDomain.Problem.DNS_ERROR)
        self.assertEqual(domain.status, StoreDomain.Status.PENDING)

    def test_a_name_another_store_got_first_is_taken(self):
        other = Store.objects.create(organization=self.org, name="B", slug="b")
        self.activate(other, "shop.example.com")

        with self.good_dns(self.domain):
            domain = services.check(self.domain)

        self.assertEqual(domain.status, StoreDomain.Status.PENDING)
        self.assertEqual(domain.problem, StoreDomain.Problem.TAKEN)

    def test_checks_stop_after_the_retry_period_and_the_button_starts_them_again(self):
        StoreDomain.objects.filter(pk=self.domain.pk).update(
            pending_since=timezone.now() - services.RETRY_PERIOD - timedelta(minutes=1)
        )
        with fake_dns():
            stopped = services.check(self.domain)
        self.assertEqual(stopped.status, StoreDomain.Status.FAILED)
        self.assertTrue(OutboxEvent.objects.filter(event_type="domain.failed").exists())
        self.assertNotIn(stopped, services.due_for_check())

        with fake_dns():
            again = services.check(stopped, manual=True)
        self.assertEqual(again.status, StoreDomain.Status.PENDING)
        self.assertIn(again, services.due_for_check())

    def test_an_active_domain_goes_back_to_pending_after_repeated_failures(self):
        domain = self.activate(
            Store.objects.create(organization=self.org, name="C", slug="c"), "c.example.com"
        )

        with fake_dns(addresses={"c.example.com": {"198.51.100.7"}}):
            for _ in range(services.LOST_AFTER - 1):
                domain = services.check(domain)
                self.assertEqual(domain.status, StoreDomain.Status.VERIFIED)
            domain = services.check(domain)

        self.assertEqual(domain.status, StoreDomain.Status.PENDING)
        self.assertIsNone(services.store_for_host("c.example.com"))
        self.assertTrue(OutboxEvent.objects.filter(event_type="domain.lost").exists())

    def test_an_active_domain_needs_only_its_addresses(self):
        domain = self.activate(
            Store.objects.create(organization=self.org, name="C", slug="c"), "c.example.com"
        )

        with fake_dns(addresses={"c.example.com": {PLATFORM}}):
            domain = services.check(domain)

        self.assertEqual(domain.status, StoreDomain.Status.VERIFIED)
        self.assertEqual(domain.failures, 0)

    def test_the_task_checks_pending_and_stale_active_domains_only(self):
        fresh = self.activate(
            Store.objects.create(organization=self.org, name="C", slug="c"), "c.example.com"
        )
        stale = self.activate(
            Store.objects.create(organization=self.org, name="D", slug="d"), "d.example.com"
        )
        StoreDomain.objects.filter(pk=stale.pk).update(
            last_checked_at=timezone.now() - services.RECHECK_ACTIVE - timedelta(minutes=1)
        )

        due = set(services.due_for_check())

        self.assertEqual(due, {self.domain, stale})
        self.assertNotIn(fresh, due)
        with fake_dns():
            self.assertEqual(services.check_due(), 2)

    @override_settings(DEBUG=True)
    def test_development_localhost_names_need_no_dns(self):
        local = services.set_domain(
            Store.objects.create(organization=self.org, name="L", slug="l"), "my.localhost"
        )

        self.assertEqual(services.check(local).status, StoreDomain.Status.VERIFIED)


class HostTests(DomainTestCase):
    def setUp(self):
        super().setUp()
        self.activate(self.store, "shop.example.com")
        self.domain_client = Client(HTTP_HOST="shop.example.com")
        html = mock.patch(
            "backend.apps.seo.views.storefront_html",
            return_value='<html lang="en"><head><title>x</title></head><body></body></html>',
        )
        html.start()
        self.addCleanup(html.stop)

    def test_unknown_and_pending_hosts_get_400(self):
        services.set_domain(
            Store.objects.create(organization=self.org, name="B", slug="b"), "b.example.com"
        )

        self.assertEqual(Client(HTTP_HOST="evil.example.com").get("/").status_code, 400)
        self.assertEqual(Client(HTTP_HOST="b.example.com").get("/").status_code, 400)

    def test_the_domain_serves_the_storefront_with_short_paths(self):
        page = self.domain_client.get("/")
        product = self.domain_client.get("/product/missing")

        html = page.content.decode()
        self.assertEqual(page.status_code, 200)
        self.assertIn(f'<meta name="kramio-store" content="{self.store.id}">', html)
        self.assertIn('<link rel="canonical" href="https://shop.example.com/">', html)
        self.assertEqual(product.status_code, 404)  # the app's page, the product is unknown
        self.assertIn("kramio-store", product.content.decode())
        api = self.domain_client.get(f"/api/v1/storefront/stores/{self.store.id}/")
        self.assertEqual(api.status_code, 200)

    def test_the_domain_does_not_serve_the_panel_or_internal_paths(self):
        for path in ("/api/v1/stores/", "/admin/", "/api/metrics/", "/api/internal/domains/ask/"):
            with self.subTest(path=path):
                self.assertEqual(self.domain_client.get(path).status_code, 404)

    def test_old_platform_links_move_to_the_domain(self):
        platform = Client(HTTP_HOST="shop.platform.test")

        page = platform.get(f"/store/{self.store.id}/product/beans", {"q": "x"})
        home = platform.get(f"/store/{self.store.id}/")
        on_domain = self.domain_client.get(f"/store/{self.store.id}/checkout")
        other = self.domain_client.get(
            f"/store/{Store.objects.create(organization=self.org, name='B', slug='b').id}/"
        )

        self.assertEqual(
            (page.status_code, page["Location"]),
            (301, "https://shop.example.com/product/beans?q=x"),
        )
        self.assertEqual(home["Location"], "https://shop.example.com/")
        self.assertEqual((on_domain.status_code, on_domain["Location"]), (301, "/checkout"))
        self.assertEqual(other.status_code, 404)

    def test_robots_and_sitemaps_follow_the_domain(self):
        platform = Client(HTTP_HOST="shop.platform.test")

        robots = self.domain_client.get("/robots.txt").content.decode()
        sitemap = self.domain_client.get("/sitemap.xml").content.decode()
        index = platform.get("/sitemap.xml").content.decode()
        moved = platform.get(f"/store/{self.store.id}/sitemap.xml")

        self.assertIn("Disallow: /checkout", robots)
        self.assertIn("Sitemap: https://shop.example.com/sitemap.xml", robots)
        self.assertIn("<loc>https://shop.example.com/</loc>", sitemap)
        self.assertNotIn(str(self.store.id), index)
        self.assertEqual(moved["Location"], "https://shop.example.com/sitemap.xml")

    def test_links_to_the_store_use_the_domain(self):
        from backend.apps.checkout.services import order_page_url
        from backend.apps.stores.serializers import storefront_url

        order = mock.Mock(id="order-1", store_id=self.store.id)
        with mock.patch("backend.apps.checkout.services.order_access_token", return_value="t"):
            self.assertEqual(
                order_page_url(order), "https://shop.example.com/order/order-1#token=t"
            )
        self.assertEqual(storefront_url(self.store), "https://shop.example.com/")

    def test_caddy_may_get_a_certificate_only_for_an_active_domain(self):
        services.set_domain(
            Store.objects.create(organization=self.org, name="B", slug="b"), "b.example.com"
        )
        internal = Client()  # Caddy calls the backend by its internal name

        self.assertEqual(
            internal.get("/api/internal/domains/ask/", {"domain": "shop.example.com"}).status_code,
            200,
        )
        self.assertEqual(
            internal.get("/api/internal/domains/ask/", {"domain": "SHOP.example.com."}).status_code,
            200,
        )
        self.assertEqual(
            internal.get("/api/internal/domains/ask/", {"domain": "b.example.com"}).status_code, 404
        )
        self.assertEqual(internal.get("/api/internal/domains/ask/").status_code, 404)

    def test_unknown_names_are_cached_so_they_do_not_reach_the_database_each_time(self):
        Client(HTTP_HOST="random.example.com").get("/")

        self.assertEqual(cache.get("domains:host:random.example.com"), "")
        with self.assertNumQueries(0):
            Client(HTTP_HOST="random.example.com").get("/")


class PanelTests(DomainTestCase):
    def setUp(self):
        super().setUp()
        self.url = f"/api/v1/stores/{self.store.id}/domain/"

    def panel(self, role=Membership.Role.OWNER):
        user = User.objects.create_user(email=f"{role}@example.com")
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def test_owner_connects_checks_and_removes_a_domain(self):
        client = self.panel()

        empty = client.get(self.url).json()
        connected = client.put(self.url, {"hostname": "Shop.Example.com"}, format="json").json()
        domain = StoreDomain.objects.get()
        with self.good_dns(domain):
            checked = client.post(f"{self.url}check/").json()
        store = client.get(f"/api/v1/stores/{self.store.id}/").json()
        removed = client.delete(self.url).json()

        self.assertIsNone(empty["domain"])
        self.assertEqual(empty["target"], "shop.platform.test")
        self.assertEqual(connected["domain"]["status"], "pending")
        self.assertEqual(connected["domain"]["txt_name"], "_kramio.shop.example.com")
        self.assertEqual(connected["domain"]["txt_value"], domain.token)
        self.assertEqual(checked["domain"]["status"], "verified")
        self.assertEqual(checked["domain"]["url"], "https://shop.example.com/")
        self.assertEqual(store["storefront_url"], "https://shop.example.com/")
        self.assertIsNone(removed["domain"])

    def test_a_wrong_name_is_explained(self):
        response = self.panel().put(self.url, {"hostname": "https://x"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("hostname", response.json())

    def test_check_needs_a_domain(self):
        self.assertEqual(self.panel().post(f"{self.url}check/").status_code, 404)

    def test_only_store_managers_change_the_domain(self):
        client = self.panel(Membership.Role.SALES)

        self.assertEqual(
            client.put(self.url, {"hostname": "shop.example.com"}, format="json").status_code, 403
        )
        self.assertFalse(StoreDomain.objects.exists())


class NotificationTests(DomainTestCase):
    def test_store_managers_hear_that_the_domain_is_active(self):
        from backend.apps.notifications import handlers
        from backend.apps.notifications.models import Notification

        for email, role in (("o@example.com", "owner"), ("s@example.com", "sales")):
            user = User.objects.create_user(email=email)
            Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        domain = services.set_domain(self.store, "shop.example.com")
        with self.good_dns(domain):
            services.check(domain)
        event = OutboxEvent.objects.get(event_type="domain.verified")

        handlers.domain_verified(event)
        handlers.domain_verified(event)  # a repeated event: no second notification

        note = Notification.objects.get()
        self.assertEqual(note.user.email, "o@example.com")
        self.assertEqual(note.kind, "domain.verified")
        self.assertEqual(note.params, {"hostname": "shop.example.com", "store": "Acme"})
        self.assertEqual(note.link, f"/stores/{self.store.id}?tab=domain")
