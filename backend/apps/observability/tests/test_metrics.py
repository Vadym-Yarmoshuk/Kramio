"""Prometheus metrics endpoint (plan U2.4)."""

import uuid
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from backend.apps.events.models import EventDelivery, OutboxEvent
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Organization
from backend.apps.payments.models import Payment
from backend.apps.stores.models import Store

TOKEN = "t" * 40
URL = "/api/metrics/"


def value(body: str, name: str) -> float:
    for line in body.splitlines():
        if line.startswith(f"{name} ") or line.startswith(f"{name}{{"):
            return float(line.rsplit(" ", 1)[1])
    raise AssertionError(f"{name} not in the output")


class AccessTests(TestCase):
    @override_settings(METRICS_TOKEN="")
    def test_off_without_a_token(self):
        self.assertEqual(self.client.get(URL).status_code, 404)

    @override_settings(METRICS_TOKEN=TOKEN)
    def test_the_token_is_required(self):
        self.assertEqual(self.client.get(URL).status_code, 401)
        wrong = self.client.get(URL, HTTP_AUTHORIZATION="Bearer " + "x" * 40)
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong["WWW-Authenticate"], "Bearer")

        response = self.client.get(URL, HTTP_AUTHORIZATION=f"Bearer {TOKEN}")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))
        self.assertIn('kramio_build_info{version="', response.content.decode())


@override_settings(METRICS_TOKEN=TOKEN)
class ValueTests(TestCase):
    def scrape(self) -> str:
        return self.client.get(URL, HTTP_AUTHORIZATION=f"Bearer {TOKEN}").content.decode()

    def event(self, **fields):
        return OutboxEvent.objects.create(
            event_type="test.event", aggregate_type="test", aggregate_id=uuid.uuid4(), **fields
        )

    def test_outbox_backlog_and_dead_letters(self):
        old = self.event()
        OutboxEvent.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(minutes=12)
        )
        self.event()
        self.event(published_at=timezone.now())
        done = self.event(published_at=timezone.now())
        EventDelivery.objects.create(event=done, handler="a", status=EventDelivery.Status.FAILED)
        EventDelivery.objects.create(event=done, handler="d", status=EventDelivery.Status.FAILED)
        EventDelivery.objects.create(event=done, handler="b", status=EventDelivery.Status.PENDING)
        EventDelivery.objects.create(event=done, handler="c", status=EventDelivery.Status.PROCESSED)

        body = self.scrape()

        self.assertEqual(value(body, "kramio_outbox_pending_events"), 2)
        self.assertGreaterEqual(value(body, "kramio_outbox_oldest_pending_seconds"), 12 * 60)
        self.assertEqual(value(body, "kramio_outbox_failed_deliveries"), 2)
        self.assertEqual(value(body, "kramio_outbox_retrying_deliveries"), 1)

    def test_an_empty_outbox_has_no_age(self):
        self.assertEqual(value(self.scrape(), "kramio_outbox_oldest_pending_seconds"), 0)

    def test_orders_and_payments(self):
        org = Organization.objects.create(name="Acme", slug="acme", status="active")
        store = Store.objects.create(organization=org, name="Shop", slug="shop")
        customer = Customer.objects.create(organization=org, email="anna@example.com")
        orders = [
            Order.objects.create(
                organization=org, store=store, customer=customer, currency="PLN", source=source
            )
            for source in (Order.Source.CHECKOUT, Order.Source.CHECKOUT, Order.Source.PANEL)
        ]
        for status in (Payment.Status.FAILED, Payment.Status.FAILED, Payment.Status.PENDING):
            Payment.objects.create(
                organization=org,
                order=orders[0],
                provider="bank_transfer",
                status=status,
                amount="10.00",
                currency="PLN",
            )

        body = self.scrape()

        self.assertIn('kramio_orders_total{source="checkout"} 2.0', body)
        self.assertIn('kramio_orders_total{source="panel"} 1.0', body)
        self.assertEqual(value(body, "kramio_payments_failed_total"), 2)
        self.assertEqual(value(body, "kramio_payments_pending"), 1)
        self.assertNotIn("acme", body)  # no organization data
