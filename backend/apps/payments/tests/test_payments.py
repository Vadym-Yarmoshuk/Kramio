import json
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.events import services as events
from backend.apps.events.models import OutboxEvent
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment, PaymentEvent, Refund
from backend.apps.payments.providers import (
    PaymentProvider,
    PaymentStart,
    register_provider,
    unregister_provider,
)
from backend.apps.payments.providers.fake import FakeOnlineProvider, sign, signed_event
from backend.apps.payments.services import expire_unpaid_orders
from backend.apps.stores.models import Store

ADDRESS = {
    "first_name": "Anna",
    "last_name": "Nowak",
    "line1": "ul. Testowa 1",
    "city": "Warszawa",
    "postal_code": "00-001",
    "country_code": "PL",
}
WEBHOOK = "/api/v1/payments/webhooks/fake_online/"


def deliver_inline(event, handler):
    events.process_delivery(event.id, handler.name)


@override_settings(CHECKOUT_FAKE_PAYMENTS=True)
class PaymentTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Mug",
            slug="mug",
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="MUG-1"
        )
        Price.objects.create(
            organization=self.org, variant=self.variant, amount=Decimal("100.00"), currency="PLN"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.stock = StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=5
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"
        self.guest = Client(enforce_csrf_checks=True)
        self.guest.get(f"{self.base}/cart/")
        self.csrf = {"HTTP_X_CSRFTOKEN": self.guest.cookies["csrftoken"].value}

    def place(self, payment_method="fake_online"):
        """A storefront order for 100.00 + 16.99 shipping. Returns (order, token)."""
        self.guest.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            content_type="application/json",
            **self.csrf,
        )
        response = self.guest.post(
            f"{self.base}/checkout/",
            {
                "email": "anna@example.com",
                "first_name": "Anna",
                "last_name": "Nowak",
                "shipping_method": "courier",
                "payment_method": payment_method,
                "shipping_address": ADDRESS,
                "accept_terms": True,
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            **self.csrf,
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        return Order.objects.get(pk=body["order"]["id"]), body["access_token"]

    def deliver(self, body, signature=None):
        return self.client.post(
            WEBHOOK,
            body,
            content_type="application/json",
            HTTP_X_FAKE_SIGNATURE=signature or sign(body),
        )

    def staff(self, role=Membership.Role.OWNER):
        user = self.owner
        if role != Membership.Role.OWNER:
            user = User.objects.create_user(email=f"{role}@example.com", password="x")
            Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def pay(self, order):
        body, signature = signed_event(order.payments.get(status="pending"), "succeeded")
        self.assertEqual(self.deliver(body, signature).json()["outcomes"], ["applied"])
        order.refresh_from_db()


class WebhookTests(PaymentTestCase):
    def test_a_signed_success_event_marks_the_order_paid(self):
        order, _ = self.place()
        body, signature = signed_event(order.payments.get(), "succeeded")

        response = self.deliver(body, signature)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"received": 1, "outcomes": ["applied"]})
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(PaymentEvent.objects.get().outcome, PaymentEvent.Outcome.APPLIED)

    def test_a_repeated_delivery_is_applied_only_once(self):
        order, _ = self.place()
        body, signature = signed_event(order.payments.get(), "succeeded")

        first = self.deliver(body, signature)
        second = self.deliver(body, signature)

        self.assertEqual(first.json()["outcomes"], ["applied"])
        self.assertEqual(second.json()["outcomes"], ["duplicate"])
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.assertEqual(OutboxEvent.objects.filter(event_type="order.paid").count(), 1)

    def test_an_invalid_signature_changes_nothing(self):
        order, _ = self.place()
        body, _ = signed_event(order.payments.get(), "succeeded")

        response = self.deliver(body, "sha256=forged")

        self.assertEqual(response.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertFalse(PaymentEvent.objects.exists())

    def test_unknown_providers_and_providers_without_webhooks_are_rejected(self):
        self.assertEqual(self.client.post("/api/v1/payments/webhooks/nope/").status_code, 404)
        response = self.client.post("/api/v1/payments/webhooks/bank_transfer/", {})
        self.assertEqual(response.status_code, 400)

    def test_an_amount_mismatch_is_rejected(self):
        order, _ = self.place()
        data = json.loads(signed_event(order.payments.get(), "succeeded")[0])
        data["amount"] = "1.00"  # signed correctly, but not what the order costs
        body = json.dumps(data).encode()

        response = self.deliver(body)

        self.assertEqual(response.json()["outcomes"], ["rejected"])
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)

    def test_a_payment_after_cancellation_needs_review(self):
        order, _ = self.place()
        payment = order.payments.get()
        self.staff().patch(f"/api/v1/orders/{order.id}/", {"status": "cancelled"}, format="json")
        body, signature = signed_event(payment, "succeeded")

        response = self.deliver(body, signature)

        self.assertEqual(response.json()["outcomes"], ["needs_review"])
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertTrue(OutboxEvent.objects.filter(event_type="payment.needs_review").exists())

    def test_a_failure_event_marks_the_payment_failed(self):
        order, _ = self.place()
        body, signature = signed_event(order.payments.get(), "failed")

        self.assertEqual(self.deliver(body, signature).json()["outcomes"], ["applied"])

        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.FAILED)


class RetryTests(PaymentTestCase):
    def retry(self, order, token, method="fake_online"):
        return self.guest.post(
            f"{self.base}/orders/{order.id}/payment/retry/",
            {"payment_method": method},
            content_type="application/json",
            HTTP_X_ORDER_TOKEN=token,
            **self.csrf,
        )

    def test_a_failed_payment_can_be_paid_again(self):
        order, token = self.place()
        body, signature = signed_event(order.payments.get(), "failed")
        self.deliver(body, signature)

        response = self.retry(order, token)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["payment_status"], "pending")
        self.assertEqual(
            sorted(order.payments.values_list("status", flat=True)), ["failed", "pending"]
        )
        self.pay(order)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)

    def test_only_a_failed_payment_can_be_retried(self):
        order, token = self.place()
        self.assertEqual(self.retry(order, token).status_code, 409)

    def test_the_order_token_is_required(self):
        order, _ = self.place()
        self.assertEqual(self.retry(order, "wrong").status_code, 404)

    def test_the_method_must_be_available(self):
        order, token = self.place()
        body, signature = signed_event(order.payments.get(), "failed")
        self.deliver(body, signature)
        self.assertEqual(self.retry(order, token, method="cash").status_code, 400)


class RefundTests(PaymentTestCase):
    def refund(self, order, amount, client=None):
        return (client or self.staff()).post(
            f"/api/v1/orders/{order.id}/refunds/",
            {"amount": amount, "reason": "Damaged"},
            format="json",
        )

    def test_partial_then_full_refund(self):
        order, _ = self.place()
        self.pay(order)

        first = self.refund(order, "50.00")
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.data["status"], "succeeded")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PARTIALLY_REFUNDED)
        detail = self.staff().get(f"/api/v1/orders/{order.id}/").data
        self.assertEqual(detail["refundable_amount"], "66.99")

        self.assertEqual(self.refund(order, "66.99").status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.REFUNDED)
        self.assertEqual(order.payments.get().status, Payment.Status.REFUNDED)
        self.assertEqual(len(self.staff().get(f"/api/v1/orders/{order.id}/refunds/").data), 2)

    def test_cannot_refund_more_than_was_paid(self):
        order, _ = self.place()
        self.pay(order)

        self.assertEqual(self.refund(order, "116.99").status_code, 201)
        response = self.refund(order, "0.01")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Refund.objects.count(), 1)

    def test_an_unpaid_order_cannot_be_refunded(self):
        order, _ = self.place()
        self.assertEqual(self.refund(order, "10.00").status_code, 409)

    def test_a_provider_failure_keeps_the_money_refundable(self):
        order, _ = self.place()
        self.pay(order)

        secret_detail = "account acct_platform_123 has insufficient balance"
        with mock.patch.object(
            FakeOnlineProvider, "refund", side_effect=RuntimeError(secret_detail)
        ):
            response = self.refund(order, "116.99")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "failed")
        # Merchants get a generic reason; the provider's message stays in the server log.
        self.assertIn("RuntimeError", response.data["failure_reason"])
        self.assertNotIn("acct_platform", response.data["failure_reason"])
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(self.refund(order, "116.99").data["status"], "succeeded")

    def test_sales_staff_cannot_refund(self):
        order, _ = self.place()
        self.pay(order)
        response = self.refund(order, "10.00", client=self.staff(Membership.Role.SALES))
        self.assertEqual(response.status_code, 403)

    def test_the_buyer_is_emailed_about_a_refund(self):
        order, _ = self.place()
        self.pay(order)
        self.refund(order, "16.99")
        mail.outbox.clear()

        events.dispatch_pending(enqueue=deliver_inline)

        self.assertIn(f"Zwrot za zamówienie {order.number}", [m.subject for m in mail.outbox])


class ExpiryTests(PaymentTestCase):
    def test_an_unpaid_bank_transfer_expires_after_due_days_plus_grace(self):
        order, _ = self.place(payment_method="bank_transfer")
        payment = order.payments.get()
        deadline = payment.created_at + timedelta(days=7 + 2)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 1)

        self.assertEqual(expire_unpaid_orders(now=deadline - timedelta(minutes=1)), 0)
        self.assertEqual(expire_unpaid_orders(now=deadline + timedelta(minutes=1)), 1)

        order.refresh_from_db()
        payment.refresh_from_db()
        self.stock.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(payment.status, Payment.Status.CANCELLED)
        self.assertEqual(self.stock.reserved_quantity, 0)
        self.assertTrue(OutboxEvent.objects.filter(event_type="order.expired").exists())

    def test_expiry_looks_past_open_orders_that_are_not_due(self):
        # Plan U3.6: the oldest open order is not due yet; the run must still reach the next.
        waiting, _ = self.place(payment_method="bank_transfer")
        due, _ = self.place()
        also_due, _ = self.place()
        now = also_due.payments.get().created_at + timedelta(hours=25)

        self.assertEqual(expire_unpaid_orders(now=now, batch=1), 1)  # the batch limits a run

        for order in (waiting, due, also_due):
            order.refresh_from_db()
        self.assertEqual(waiting.status, Order.Status.CONFIRMED)
        self.assertEqual(due.status, Order.Status.CANCELLED)
        self.assertEqual(also_due.status, Order.Status.CONFIRMED)
        self.assertEqual(expire_unpaid_orders(now=now, batch=1), 1)

    def test_an_online_payment_expires_after_the_timeout(self):
        order, _ = self.place()
        created = order.payments.get().created_at
        self.assertEqual(expire_unpaid_orders(now=created + timedelta(hours=23)), 0)
        self.assertEqual(expire_unpaid_orders(now=created + timedelta(hours=25)), 1)

    def test_paid_orders_never_expire(self):
        order, _ = self.place()
        self.pay(order)
        self.assertEqual(expire_unpaid_orders(now=order.created_at + timedelta(days=365)), 0)

    def test_the_buyer_is_emailed_when_an_order_expires(self):
        order, _ = self.place()
        expire_unpaid_orders(now=order.created_at + timedelta(days=2))
        mail.outbox.clear()

        events.dispatch_pending(enqueue=deliver_inline)

        subjects = [m.subject for m in mail.outbox]
        self.assertIn(f"Zamówienie {order.number} zostało anulowane", subjects)


class ShippingEmailTests(PaymentTestCase):
    def test_the_buyer_is_emailed_when_the_order_ships(self):
        order, _ = self.place()
        self.pay(order)
        staff = self.staff()
        for status in ("processing", "shipped"):
            response = staff.patch(f"/api/v1/orders/{order.id}/", {"status": status}, format="json")
            self.assertEqual(response.status_code, 200, response.content)
        mail.outbox.clear()

        events.dispatch_pending(enqueue=deliver_inline)

        subjects = [m.subject for m in mail.outbox]
        self.assertIn(f"Zamówienie {order.number} zostało wysłane", subjects)


class HostedPageProvider(PaymentProvider):
    """A provider from a module: sends the buyer to a hosted payment page."""

    code = "test_hosted"
    label = "Hosted test provider"

    def start(self, payment):
        return PaymentStart(
            redirect_url=f"https://pay.example.com/session/{payment.id}",
            provider_reference=f"sess_{payment.id.hex}",
        )

    def payment_deadline(self, payment):
        return payment.created_at + timedelta(hours=1)


class ProviderRegistryTests(PaymentTestCase):
    def setUp(self):
        super().setUp()
        register_provider(HostedPageProvider())
        self.addCleanup(unregister_provider, HostedPageProvider.code)

    def test_a_module_provider_is_offered_and_redirects_the_buyer(self):
        options = self.guest.get(f"{self.base}/checkout/options/").json()
        self.assertIn("test_hosted", [method["code"] for method in options["payment_methods"]])

        order, token = self.place(payment_method="test_hosted")

        payment = order.payments.get()
        self.assertEqual(payment.provider_reference, f"sess_{payment.id.hex}")
        detail = self.guest.get(f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=token).json()
        self.assertEqual(
            detail["payment"]["redirect_url"], f"https://pay.example.com/session/{payment.id}"
        )

    def test_a_code_cannot_be_taken_by_another_provider(self):
        class Impostor(HostedPageProvider):
            pass

        with self.assertRaisesMessage(ValueError, "already registered"):
            register_provider(Impostor())

    @override_settings(CHECKOUT_FAKE_PAYMENTS=False)
    def test_the_simulator_is_not_offered_in_production(self):
        options = self.guest.get(f"{self.base}/checkout/options/").json()
        self.assertNotIn("fake_online", [method["code"] for method in options["payment_methods"]])


class FakeWebhookHardeningTests(PaymentTestCase):
    def test_a_body_that_is_not_utf8_is_rejected_not_a_server_error(self):
        response = self.client.post(
            WEBHOOK,
            bytes([255, 254, 0]) + b"garbage",
            content_type="application/json",
            HTTP_X_FAKE_SIGNATURE="sha256=00",
        )
        self.assertEqual(response.status_code, 400)

    @override_settings(CHECKOUT_FAKE_PAYMENTS=False)
    def test_the_simulator_webhook_is_refused_when_the_simulator_is_off(self):
        order, _ = self.place(payment_method="bank_transfer")
        payment = order.payments.get()
        body, signature = signed_event(payment, "succeeded")
        response = self.deliver(body, signature)
        self.assertEqual(response.status_code, 400)
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PENDING)
