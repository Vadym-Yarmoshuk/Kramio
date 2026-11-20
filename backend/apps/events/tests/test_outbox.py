import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import unquote

from django.core import mail
from django.db import transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.events import services
from backend.apps.events.models import EventDelivery, OutboxEvent
from backend.apps.events.registry import subscribe
from backend.apps.organizations.handlers import INVITATION_CREATED
from backend.apps.organizations.models import Invitation, Membership, Organization
from backend.apps.stores.models import Store

FLAKY_EVENT = "test.flaky"
calls = {"flaky": 0, "fail": True}


@subscribe(FLAKY_EVENT, name="test.flaky_handler", queue="commerce.test")
def flaky_handler(event):
    calls["flaky"] += 1
    if calls["fail"]:
        raise ConnectionError("SMTP is down")


def run_deliveries_inline(event, handler):
    services.process_delivery(event.id, handler.name)


class RecordEventGuardTests(SimpleTestCase):
    def test_record_event_requires_a_surrounding_transaction(self):
        with self.assertRaises(RuntimeError):
            services.record_event(event_type="x", aggregate_type="x", aggregate_id=uuid.uuid4())


class OutboxTests(TestCase):
    def setUp(self):
        calls.update(flaky=0, fail=True)
        self.owner = User.objects.create_user(
            email="owner@example.com", password="x", email_verified=True
        )
        self.org = Organization.objects.create(
            name="Acme\nInjected: header", slug="acme", status=Organization.Status.ACTIVE
        )
        Membership.objects.create(
            organization=self.org,
            user=self.owner,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def invite(self, email="invitee@example.com"):
        response = self.client.post(
            f"/api/v1/organizations/{self.org.id}/invitations/",
            {"email": email, "role": "sales"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response

    def flaky_event(self):
        with transaction.atomic():
            return services.record_event(
                event_type=FLAKY_EVENT,
                aggregate_type="test",
                aggregate_id=uuid.uuid4(),
                sensitive_payload={"secret": "s"},
            )

    # --- Recording --------------------------------------------------------

    def test_invitation_records_event_with_token_only_in_sensitive_payload(self):
        response = self.invite()

        event = OutboxEvent.objects.get(event_type=INVITATION_CREATED)
        token = unquote(response.data["invitation_url"].split("#invite=", 1)[1])
        self.assertEqual(event.sensitive_payload, {"token": token})
        self.assertNotIn(token, str(event.envelope()))
        self.assertEqual(event.envelope()["organization_id"], str(self.org.id))
        self.assertTrue(response.data["email_queued"])
        self.assertIsNone(event.published_at)

    def test_dispatch_is_requested_after_commit_and_broker_errors_are_swallowed(self):
        with patch("backend.apps.events.tasks.dispatch_outbox.apply_async") as apply_async:
            with self.captureOnCommitCallbacks(execute=True):
                self.invite()
            apply_async.assert_called_once()

            apply_async.reset_mock(side_effect=True)
            apply_async.side_effect = ConnectionRefusedError("broker down")
            with self.captureOnCommitCallbacks(execute=True):
                response = self.invite("second@example.com")
            self.assertEqual(response.status_code, 201)

    def test_no_event_is_kept_when_the_business_transaction_rolls_back(self):
        with self.assertRaises(ValueError), transaction.atomic():
            services.record_event(
                event_type="order.created", aggregate_type="order", aggregate_id=uuid.uuid4()
            )
            raise ValueError("business rule failed")

        self.assertFalse(OutboxEvent.objects.exists())

    # --- Dispatch and delivery --------------------------------------------

    def test_invitation_email_is_sent_once_and_token_is_cleared(self):
        response = self.invite()

        self.assertEqual(services.dispatch_pending(enqueue=run_deliveries_inline), 1)

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["invitee@example.com"])
        self.assertIn(response.data["invitation_url"], message.body)
        self.assertNotIn("\n", message.subject)
        event = OutboxEvent.objects.get()
        self.assertIsNotNone(event.published_at)
        self.assertIsNone(event.sensitive_payload)

        # A duplicate delivery (at-least-once transport) must not send a second email.
        self.assertEqual(
            services.process_delivery(event.id, "notifications.send_invitation_email"),
            "duplicate",
        )
        self.assertEqual(len(mail.outbox), 1)

    def test_revoked_invitation_is_not_emailed(self):
        self.invite()
        Invitation.objects.update(revoked_at=timezone.now())

        services.dispatch_pending(enqueue=run_deliveries_inline)

        self.assertEqual(mail.outbox, [])
        delivery = EventDelivery.objects.get()
        self.assertEqual(delivery.status, EventDelivery.Status.PROCESSED)

    def test_enqueue_failure_is_retried_later_with_backoff(self):
        self.invite()

        def broken_enqueue(event, handler):
            raise ConnectionRefusedError("broker down")

        self.assertEqual(services.dispatch_pending(enqueue=broken_enqueue), 0)
        event = OutboxEvent.objects.get()
        self.assertIsNone(event.published_at)
        self.assertEqual(event.attempts, 1)
        self.assertIn("broker down", event.last_error)
        self.assertGreater(event.next_attempt_at, timezone.now())

        # Not due yet: nothing happens.
        self.assertEqual(services.dispatch_pending(enqueue=run_deliveries_inline), 0)
        OutboxEvent.objects.update(next_attempt_at=timezone.now())
        self.assertEqual(services.dispatch_pending(enqueue=run_deliveries_inline), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_events_without_handlers_are_marked_published(self):
        with transaction.atomic():
            services.record_event(
                event_type="nobody.listens", aggregate_type="x", aggregate_id=uuid.uuid4()
            )

        self.assertEqual(services.dispatch_pending(enqueue=run_deliveries_inline), 1)
        self.assertIsNotNone(OutboxEvent.objects.get().published_at)

    def test_failed_handler_stays_pending_then_becomes_dead_letter(self):
        event = self.flaky_event()

        with self.assertRaises(ConnectionError):
            services.process_delivery(event.id, "test.flaky_handler")
        delivery = EventDelivery.objects.get()
        self.assertEqual(delivery.status, EventDelivery.Status.PENDING)
        self.assertEqual(delivery.attempts, 1)
        event.refresh_from_db()
        self.assertIsNotNone(event.sensitive_payload)

        with self.assertRaises(ConnectionError):
            services.process_delivery(event.id, "test.flaky_handler", final_attempt=True)
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, EventDelivery.Status.FAILED)
        self.assertIn("SMTP is down", delivery.last_error)
        event.refresh_from_db()
        self.assertIsNone(event.sensitive_payload)

    def test_handler_succeeds_on_retry(self):
        event = self.flaky_event()
        with self.assertRaises(ConnectionError):
            services.process_delivery(event.id, "test.flaky_handler")

        calls["fail"] = False
        self.assertEqual(services.process_delivery(event.id, "test.flaky_handler"), "processed")
        self.assertEqual(services.process_delivery(event.id, "test.flaky_handler"), "duplicate")
        self.assertEqual(calls["flaky"], 2)

    def test_celery_task_retries_and_records_dead_letter_on_last_attempt(self):
        from celery.exceptions import Retry

        from backend.apps.events.tasks import HANDLER_MAX_RETRIES, handle_event

        event = self.flaky_event()
        with patch.object(handle_event, "retry", side_effect=Retry()) as retry:
            with self.assertRaises(Retry):
                handle_event.run(str(event.id), "test.flaky_handler")
            retry.assert_called_once()

        handle_event.push_request(retries=HANDLER_MAX_RETRIES)
        try:
            self.assertEqual(handle_event.run(str(event.id), "test.flaky_handler"), "failed")
        finally:
            handle_event.pop_request()
        self.assertEqual(EventDelivery.objects.get().status, EventDelivery.Status.FAILED)

    # --- Retention --------------------------------------------------------

    def test_purge_keeps_failed_and_recent_events_and_clears_old_secrets(self):
        old = timezone.now() - timedelta(days=40)
        processed = self.flaky_event()
        calls["fail"] = False
        services.process_delivery(processed.id, "test.flaky_handler")
        calls["fail"] = True
        failed = self.flaky_event()
        with self.assertRaises(ConnectionError):
            services.process_delivery(failed.id, "test.flaky_handler", final_attempt=True)
        stale_secret = self.flaky_event()
        recent = self.flaky_event()
        OutboxEvent.objects.exclude(pk=recent.pk).update(published_at=old, created_at=old)
        OutboxEvent.objects.filter(pk=recent.pk).update(published_at=timezone.now())

        cleared, _ = services.purge_outbox()

        remaining = set(OutboxEvent.objects.values_list("id", flat=True))
        self.assertEqual(remaining, {failed.id, recent.id})
        self.assertGreaterEqual(cleared, 1)
        self.assertFalse(OutboxEvent.objects.filter(pk=stale_secret.pk).exists())


class OrderEventTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(
            name="Acme", slug="acme", status=Organization.Status.ACTIVE
        )
        Membership.objects.create(
            organization=self.org,
            user=self.user,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.store = Store.objects.create(
            organization=self.org,
            name="Main",
            slug="main",
            status=Store.Status.ACTIVE,
            default_currency="USD",
        )
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Coffee",
            slug="coffee",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="COFFEE-01"
        )
        Price.objects.create(
            organization=self.org, variant=self.variant, amount=Decimal("12.50"), currency="USD"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=10
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def test_order_lifecycle_records_events_without_personal_data(self):
        response = self.client.post(
            "/api/v1/orders/",
            {
                "store_id": str(self.store.id),
                "customer": {"email": "buyer@example.com", "first_name": "Ann"},
                "items": [{"variant_id": str(self.variant.id), "quantity": 2}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["id"]
        response = self.client.patch(
            f"/api/v1/orders/{order_id}/", {"status": "confirmed"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        # A rejected transition must not leave an event behind.
        self.client.patch(f"/api/v1/orders/{order_id}/", {"status": "draft"}, format="json")

        events = list(OutboxEvent.objects.order_by("created_at"))
        self.assertEqual(
            [event.event_type for event in events], ["order.created", "order.status_changed"]
        )
        created, changed = events
        self.assertEqual(str(created.aggregate_id), str(order_id))
        self.assertEqual(created.store_id, self.store.id)
        self.assertEqual(created.payload["items"][0]["unit_price"], "12.50")
        self.assertEqual(changed.payload["from_status"], "draft")
        self.assertEqual(changed.payload["to_status"], "confirmed")
        for event in events:
            self.assertNotIn("buyer@example.com", str(event.payload))
            self.assertNotIn("Ann", str(event.payload))
