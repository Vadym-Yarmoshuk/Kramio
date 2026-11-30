"""Outgoing webhooks: fan-out, signed requests, retries, switching off, SSRF guard, API."""

import hashlib
import hmac
import json
import threading
from datetime import timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.events.models import OutboxEvent
from backend.apps.integrations import webhooks
from backend.apps.integrations.keys import create_key
from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class Receiver:
    """A local HTTP server that records requests and answers with `status`."""

    def __init__(self):
        self.requests: list[tuple[dict, bytes]] = []
        self.status = 200
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                receiver.requests.append((dict(self.headers), body))
                self.send_response(receiver.status)
                if receiver.status in (301, 302):
                    # To itself: a client that follows redirects would ask again.
                    self.send_header("Location", receiver.url)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hooks?x=1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


LOCAL = override_settings(WEBHOOKS_ALLOW_HTTP=True, WEBHOOKS_ALLOW_PRIVATE=True)
PRODUCTION = override_settings(WEBHOOKS_ALLOW_HTTP=False, WEBHOOKS_ALLOW_PRIVATE=False)


class WebhookTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role="owner", status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.panel = APIClient()
        self.panel.force_authenticate(user=self.owner)
        session = self.panel.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        self.receiver = Receiver()
        self.addCleanup(self.receiver.close)

    def endpoint(self, events=("order.paid",), org=None, **extra):
        return WebhookEndpoint.objects.create(
            organization=org or self.org,
            url=self.receiver.url,
            events=list(events),
            secret="whsec_test",
            **extra,
        )

    def order(self):
        customer = Customer.objects.create(
            organization=self.org, email="ann@example.com", first_name="Ann"
        )
        product = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=self.owner
        )
        variant = ProductVariant.objects.create(organization=self.org, product=product, sku="MUG")
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            shipping_total=Decimal("10.00"),
        )
        OrderItem.objects.create(
            order=order,
            variant=variant,
            product_name="Mug",
            sku="MUG",
            quantity=2,
            unit_price=Decimal("20.00"),
        )
        return order

    def event(self, order, event_type="order.paid", org=None):
        return OutboxEvent.objects.create(
            organization=org or self.org,
            store_id=self.store.id,
            aggregate_type="order",
            aggregate_id=order.id,
            event_type=event_type,
            payload={"payment_id": "p1"},
        )


@LOCAL
class FanOutTests(WebhookTestCase):
    def test_only_active_endpoints_of_the_organization_that_chose_the_event_get_it(self):
        chosen = self.endpoint()
        self.endpoint(events=("order.placed",))
        self.endpoint(is_active=False)
        other = Organization.objects.create(name="Other", slug="other", status="active")
        self.endpoint(org=other)
        event = self.event(self.order())

        webhooks.fan_out(event)
        webhooks.fan_out(event)  # the outbox may run a handler twice

        delivery = WebhookDelivery.objects.get()
        self.assertEqual(delivery.endpoint, chosen)
        data = delivery.payload["data"]
        self.assertEqual(delivery.payload["type"], "order.paid")
        self.assertEqual(data["object"]["customer"]["email"], "ann@example.com")
        self.assertEqual(data["object"]["grand_total"], "50.00")
        self.assertEqual(data["details"], {"payment_id": "p1"})


@LOCAL
class SendTests(WebhookTestCase):
    def deliver(self, **endpoint_fields):
        endpoint = self.endpoint(**endpoint_fields)
        webhooks.fan_out(self.event(self.order()))
        delivery = WebhookDelivery.objects.get(endpoint=endpoint)
        return delivery, webhooks.send(delivery.id)

    def test_a_signed_request_that_the_receiver_can_verify(self):
        delivery, result = self.deliver()

        self.assertEqual(result, "sent")
        headers, body = self.receiver.requests[0]
        self.assertEqual(headers["Kramio-Event"], "order.paid")
        self.assertEqual(headers["Kramio-Delivery"], str(delivery.id))
        parts = dict(part.split("=", 1) for part in headers["Kramio-Signature"].split(","))
        expected = hmac.new(
            b"whsec_test", f"{parts['t']}.".encode() + body, hashlib.sha256
        ).hexdigest()
        self.assertTrue(hmac.compare_digest(parts["v1"], expected))
        self.assertEqual(json.loads(body)["id"], str(delivery.event_id))
        delivery.refresh_from_db()
        self.assertEqual((delivery.status, delivery.response_status), ("succeeded", 200))

    def test_a_failure_is_retried_later_and_gives_up_after_eight_attempts(self):
        self.receiver.status = 500
        delivery, result = self.deliver()

        self.assertEqual(result, "retry")
        delivery.refresh_from_db()
        self.assertEqual(delivery.attempts, 1)
        self.assertAlmostEqual(
            (delivery.next_attempt_at - timezone.now()).total_seconds(), 60, delta=5
        )
        self.assertEqual(webhooks.send(delivery.id), "skipped")  # not due yet
        for _ in range(7):
            WebhookDelivery.objects.filter(pk=delivery.pk).update(next_attempt_at=timezone.now())
            result = webhooks.send(delivery.id)
        self.assertEqual(result, "failed")
        self.assertEqual(len(self.receiver.requests), 8)

    def test_redirects_are_not_followed(self):
        self.receiver.status = 302

        _, result = self.deliver()

        self.assertEqual(result, "retry")
        self.assertEqual(len(self.receiver.requests), 1)

    def test_an_endpoint_failing_for_three_days_is_switched_off_with_an_email(self):
        self.receiver.status = 503
        # A technical member never gets these emails, even with an admin role.
        robot = User.objects.create_user(email="robot@api-keys.invalid", is_service_account=True)
        Membership.objects.create(organization=self.org, user=robot, role="admin", status="active")
        failing_since = timezone.now() - timedelta(days=3, minutes=1)

        with self.captureOnCommitCallbacks(execute=True):
            delivery, _ = self.deliver(failing_since=failing_since)

        endpoint = delivery.endpoint
        endpoint.refresh_from_db()
        self.assertFalse(endpoint.is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])  # no technical members

    def test_a_success_clears_the_failure_state(self):
        delivery, _ = self.deliver(failing_since=timezone.now() - timedelta(days=1))

        delivery.endpoint.refresh_from_db()
        self.assertIsNone(delivery.endpoint.failing_since)
        self.assertIsNotNone(delivery.endpoint.last_success_at)


@PRODUCTION
class TargetTests(WebhookTestCase):
    def test_only_public_https_addresses(self):
        for url in (
            "http://example.com/hook",
            "https://127.0.0.1/hook",
            "https://10.0.0.5/hook",
            "https://169.254.169.254/latest/meta-data",
            "https://[::1]/hook",
            "https://localhost/hook",
            "https://user:pass@example.com/hook",
        ):
            with self.subTest(url=url), self.assertRaises(webhooks.WebhookUrlError):
                webhooks.resolve(url)
        self.assertEqual(webhooks.resolve("https://8.8.8.8/x")[4], "8.8.8.8")

    @override_settings(WEBHOOKS_ALLOW_HTTP=True)
    def test_a_private_target_fails_at_send_time_too(self):
        # Saved while allowed (or the DNS answer changed later): checked again on each send.
        endpoint = self.endpoint()
        webhooks.fan_out(self.event(self.order()))

        result = webhooks.send(WebhookDelivery.objects.get(endpoint=endpoint).id)

        self.assertEqual(result, "retry")
        self.assertEqual(self.receiver.requests, [])
        self.assertIn("private", WebhookDelivery.objects.get().last_error)


class ApiTests(WebhookTestCase):
    def test_the_secret_is_shown_once_and_can_be_rotated(self):
        with LOCAL:
            created = self.panel.post(
                "/api/v1/integrations/webhooks/",
                {"url": self.receiver.url, "events": ["order.paid", "order.paid"]},
                format="json",
            )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(created.data["secret"].startswith("whsec_"))
        self.assertEqual(created.data["events"], ["order.paid"])
        listed = self.panel.get("/api/v1/integrations/webhooks/").json()
        self.assertNotIn("secret", listed[0])
        rotated = self.panel.post(
            f"/api/v1/integrations/webhooks/{created.data['id']}/rotate-secret/"
        )
        self.assertNotEqual(rotated.data["secret"], created.data["secret"])

    @PRODUCTION
    def test_private_addresses_and_unknown_events_are_refused(self):
        for body in (
            {"url": "https://127.0.0.1/x", "events": ["order.paid"]},
            {"url": "https://8.8.8.8/x", "events": ["user.deleted"]},
            {"url": "https://8.8.8.8/x", "events": []},
        ):
            response = self.panel.post("/api/v1/integrations/webhooks/", body, format="json")
            self.assertEqual(response.status_code, 400, body)

    @LOCAL
    def test_test_event_and_retry(self):
        endpoint = self.endpoint()
        url = f"/api/v1/integrations/webhooks/{endpoint.id}"

        test = self.panel.post(f"{url}/test/")
        delivery = WebhookDelivery.objects.get(pk=test.data["id"])
        WebhookDelivery.objects.filter(pk=delivery.pk).update(status="failed", attempts=8)
        retried = self.panel.post(f"/api/v1/integrations/webhook-deliveries/{delivery.id}/retry/")
        listed = self.panel.get(f"{url}/deliveries/").json()

        self.assertEqual(test.status_code, 202)
        self.assertEqual(test.data["event_type"], "webhook.test")
        self.assertEqual((retried.data["status"], retried.data["attempts"]), ("pending", 0))
        self.assertEqual([item["id"] for item in listed], [str(delivery.id)])

    @LOCAL
    def test_switching_on_clears_the_failure_state(self):
        endpoint = self.endpoint(
            is_active=False, failing_since=timezone.now(), disabled_at=timezone.now()
        )

        response = self.panel.patch(
            f"/api/v1/integrations/webhooks/{endpoint.id}/", {"is_active": True}, format="json"
        )

        self.assertTrue(response.data["is_active"])
        self.assertIsNone(response.data["failing_since"])

    def test_only_owners_and_admins_and_never_api_keys(self):
        manager = User.objects.create_user(email="manager@example.com")
        Membership.objects.create(
            organization=self.org, user=manager, role="manager", status="active"
        )
        client = APIClient()
        client.force_authenticate(user=manager)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        _, token = create_key(
            self.org, name="ERP", role="manager", expires_at=None, created_by=self.owner
        )
        keyed = APIClient()
        keyed.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        self.assertEqual(client.get("/api/v1/integrations/webhooks/").status_code, 403)
        self.assertEqual(keyed.get("/api/v1/integrations/webhooks/").status_code, 403)
