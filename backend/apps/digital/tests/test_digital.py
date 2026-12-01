import uuid
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from botocore.exceptions import EndpointConnectionError
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.digital.models import DigitalAsset, DigitalDelivery, DownloadRecord
from backend.apps.digital.services import grant_for_order, ip_network
from backend.apps.events import services as events
from backend.apps.events.models import OutboxEvent
from backend.apps.orders.models import Order
from backend.apps.orders.services import change_status
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.providers.fake import sign, signed_event
from backend.apps.payments.services import request_refund
from backend.apps.stores.models import Store

WEBHOOK = "/api/v1/payments/webhooks/fake_online/"
FILE_BYTES = b"%PDF-1.7 the e-book"


class FakeBody:
    def __init__(self, data=FILE_BYTES):
        self.data = data
        self.closed = False

    def iter_chunks(self, chunk_size):
        yield self.data

    def close(self):
        self.closed = True


def drain():
    """Run every outbox handler inline, including events that handlers record."""
    while events.dispatch_pending(
        enqueue=lambda event, handler: events.process_delivery(event.id, handler.name)
    ):
        pass


@override_settings(CHECKOUT_FAKE_PAYMENTS=True, OUTBOX_DISPATCH_ON_COMMIT=False)
class DigitalTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Books", slug="books", status=Store.Status.ACTIVE
        )
        self.product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="E-book",
            slug="e-book",
            product_type=Product.Type.DIGITAL,
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=self.product, sku="EBOOK-1"
        )
        Price.objects.create(
            organization=self.org, variant=self.variant, amount=Decimal("49.00"), currency="PLN"
        )
        self.asset = self.make_asset("E-book (PDF)")
        self.base = f"/api/v1/storefront/stores/{self.store.id}"
        self.guest = Client(enforce_csrf_checks=True)
        self.guest.get(f"{self.base}/cart/")
        self.csrf = {"HTTP_X_CSRFTOKEN": self.guest.cookies["csrftoken"].value}

    def make_asset(self, name, **policy):
        return DigitalAsset.objects.create(
            organization=self.org,
            product=self.product,
            name=name,
            storage_key=f"test/{uuid.uuid4().hex}.pdf",
            original_filename="book.pdf",
            content_type="application/pdf",
            size_bytes=len(FILE_BYTES),
            sha256="0" * 64,
            created_by=self.owner,
            **policy,
        )

    def place(self):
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
                "payment_method": "fake_online",
                "accept_terms": True,
                "accept_digital_delivery": True,
            },
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            **self.csrf,
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        return Order.objects.get(pk=body["order"]["id"]), body["access_token"]

    def pay(self, order):
        body, signature = signed_event(order.payments.get(status="pending"), "succeeded")
        response = self.client.post(
            WEBHOOK, body, content_type="application/json", HTTP_X_FAKE_SIGNATURE=signature
        )
        self.assertEqual(response.status_code, 200, response.content)
        drain()
        order.refresh_from_db()

    def paid_order(self):
        order, token = self.place()
        self.pay(order)
        return order, token

    def downloads(self, order, token):
        return self.guest.get(f"{self.base}/orders/{order.id}/downloads/", HTTP_X_ORDER_TOKEN=token)

    def link(self, order, token, delivery):
        return self.guest.post(
            f"{self.base}/orders/{order.id}/downloads/{delivery.id}/link/",
            HTTP_X_ORDER_TOKEN=token,
            **self.csrf,
        )

    def download(self, url, body=None):
        with mock.patch(
            "backend.apps.digital.api.get_private_object",
            return_value={"Body": body or FakeBody()},
        ):
            return self.guest.get(url, REMOTE_ADDR="203.0.113.77")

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


class GrantTests(DigitalTestCase):
    def test_paid_order_gets_one_delivery_per_active_file_and_an_email(self):
        archived = self.make_asset("Old edition", is_active=False)
        unlimited = self.make_asset("Audio", download_limit=None, access_days=None)

        order, token = self.paid_order()

        deliveries = DigitalDelivery.objects.filter(order=order)
        self.assertEqual({d.asset_id for d in deliveries}, {self.asset.id, unlimited.id})
        self.assertNotIn(archived.id, {d.asset_id for d in deliveries})
        pdf = deliveries.get(asset=self.asset)
        self.assertEqual(pdf.download_limit, 5)
        self.assertAlmostEqual(
            pdf.expires_at, timezone.now() + timedelta(days=30), delta=timedelta(minutes=1)
        )
        audio = deliveries.get(asset=unlimited)
        self.assertIsNone(audio.download_limit)
        self.assertIsNone(audio.expires_at)

        ready = [m for m in mail.outbox if m.subject.startswith("Pliki do pobrania")]
        self.assertEqual(len(ready), 1)
        self.assertIn(f"/order/{order.id}#token={token}", ready[0].body)
        paid = next(m for m in mail.outbox if m.subject.startswith("Otrzymaliśmy płatność"))
        self.assertNotIn("paczk", paid.body)  # nothing to ship in a digital-only order

    def test_granting_again_creates_nothing_and_sends_no_second_email(self):
        order, _ = self.paid_order()
        mail.outbox.clear()

        self.assertEqual(grant_for_order(order), [])
        drain()

        self.assertEqual(DigitalDelivery.objects.filter(order=order).count(), 1)
        self.assertEqual(mail.outbox, [])
        self.assertEqual(
            OutboxEvent.objects.filter(event_type="digital.delivery.created").count(), 1
        )

    def test_unpaid_order_gets_nothing(self):
        order, _ = self.place()
        self.assertEqual(grant_for_order(order), [])
        self.assertFalse(DigitalDelivery.objects.exists())

    def test_merchant_can_grant_a_file_added_after_the_purchase(self):
        order, _ = self.paid_order()
        bonus = self.make_asset("Bonus chapter")

        response = self.staff().post(f"/api/v1/orders/{order.id}/digital-deliveries/")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn(str(bonus.id), {row["asset_id"] for row in response.json()})


class BuyerDownloadTests(DigitalTestCase):
    def test_order_token_is_required(self):
        order, token = self.paid_order()
        self.assertEqual(self.downloads(order, "").status_code, 404)
        self.assertEqual(self.downloads(order, "x" * 64).status_code, 404)
        delivery = DigitalDelivery.objects.get(order=order)
        self.assertEqual(self.link(order, "wrong", delivery).status_code, 404)

        response = self.downloads(order, token)
        self.assertEqual(response.status_code, 200)
        [row] = response.json()
        self.assertEqual(row["name"], "E-book (PDF)")
        self.assertEqual(row["downloads_left"], 5)
        self.assertIsNone(row["unavailable_reason"])
        self.assertNotIn("storage_key", row)

    def test_signed_link_streams_the_file_and_records_the_download(self):
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)

        link = self.link(order, token, delivery)
        self.assertEqual(link.status_code, 200, link.content)
        body = FakeBody()
        response = self.download(link.json()["url"], body)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), FILE_BYTES)
        self.assertTrue(body.closed)
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        delivery.refresh_from_db()
        self.assertEqual(delivery.downloads_used, 1)
        record = DownloadRecord.objects.get(delivery=delivery)
        self.assertEqual(record.ip_network, "203.0.113.0/24")
        self.assertEqual(record.asset_version, 1)

    def test_download_limit_is_enforced_for_new_and_already_issued_links(self):
        self.asset.download_limit = 2
        self.asset.save()
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        urls = [self.link(order, token, delivery).json()["url"] for _ in range(3)]

        self.assertEqual(self.download(urls[0]).status_code, 200)
        self.assertEqual(self.download(urls[1]).status_code, 200)
        third = self.download(urls[2])

        self.assertEqual(third.status_code, 403)
        self.assertEqual(third.json()["code"], "limit_reached")
        self.assertEqual(self.link(order, token, delivery).json()["code"], "limit_reached")
        delivery.refresh_from_db()
        self.assertEqual(delivery.downloads_used, 2)

    def test_expired_access_period(self):
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        url = self.link(order, token, delivery).json()["url"]
        DigitalDelivery.objects.filter(pk=delivery.pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        response = self.download(url)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "expired")

    def test_tampered_or_old_links_do_not_work(self):
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        url = self.link(order, token, delivery).json()["url"]

        self.assertEqual(self.download(url[:-3] + "xx/").status_code, 404)
        forged = f"/api/v1/storefront/downloads/{uuid.uuid4().hex}/"
        self.assertEqual(self.download(forged).status_code, 404)
        later = timezone.now().timestamp() + 301
        with mock.patch("django.core.signing.time.time", return_value=later):
            self.assertEqual(self.download(url).status_code, 404)
        delivery.refresh_from_db()
        self.assertEqual(delivery.downloads_used, 0)

    def test_storage_failure_does_not_use_up_a_download(self):
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        url = self.link(order, token, delivery).json()["url"]

        with mock.patch(
            "backend.apps.digital.api.get_private_object",
            side_effect=EndpointConnectionError(endpoint_url="http://storage"),
        ):
            response = self.guest.get(url)

        self.assertEqual(response.status_code, 503)
        delivery.refresh_from_db()
        self.assertEqual(delivery.downloads_used, 0)

    def test_ip_network_keeps_only_the_network(self):
        self.assertEqual(ip_network("198.51.100.23"), "198.51.100.0/24")
        self.assertEqual(ip_network("2001:db8:1:2::5"), "2001:db8:1::/48")
        self.assertEqual(ip_network("unknown"), "")


class RevocationTests(DigitalTestCase):
    def test_full_refund_revokes_and_partial_refund_keeps_access(self):
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)

        request_refund(order, amount=Decimal("10.00"), reason="Partial", actor=self.owner)
        drain()
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, DigitalDelivery.Status.ACTIVE)

        request_refund(order, amount=Decimal("39.00"), reason="Rest", actor=self.owner)
        drain()
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, DigitalDelivery.Status.REVOKED)
        self.assertEqual(self.link(order, token, delivery).json()["code"], "not_paid")

    def test_cancelled_order_revokes_access(self):
        order, token = self.paid_order()
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            change_status(locked, Order.Status.CANCELLED, actor=self.owner)
        drain()

        delivery = DigitalDelivery.objects.get(order=order)
        self.assertEqual(delivery.status, DigitalDelivery.Status.REVOKED)
        self.assertEqual(self.link(order, token, delivery).status_code, 403)

    def test_merchant_revokes_restores_and_renews(self):
        self.asset.download_limit = 1
        self.asset.save()
        order, token = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        url = f"/api/v1/orders/digital-deliveries/{delivery.id}/"
        panel = self.staff()

        self.assertEqual(panel.patch(url, {"action": "revoke"}, format="json").status_code, 200)
        self.assertEqual(self.link(order, token, delivery).json()["code"], "revoked")
        panel.patch(url, {"action": "restore"}, format="json")
        self.assertEqual(
            self.download(self.link(order, token, delivery).json()["url"]).status_code, 200
        )
        self.assertEqual(self.link(order, token, delivery).json()["code"], "limit_reached")

        renewed = panel.patch(url, {"action": "renew"}, format="json").json()

        self.assertEqual(renewed["downloads_used"], 0)
        self.assertEqual(len(renewed["downloads"]), 1)  # history is kept
        self.assertEqual(self.link(order, token, delivery).status_code, 200)

    def test_viewer_cannot_change_deliveries(self):
        order, _ = self.paid_order()
        delivery = DigitalDelivery.objects.get(order=order)
        response = self.staff(Membership.Role.VIEWER).patch(
            f"/api/v1/orders/digital-deliveries/{delivery.id}/", {"action": "renew"}, format="json"
        )
        self.assertEqual(response.status_code, 403)


@mock.patch("backend.apps.digital.services.delete_private_object")
@mock.patch("backend.apps.digital.services.upload_private_object")
class PanelFileTests(DigitalTestCase):
    def upload(self, client, product, **data):
        return client.post(
            f"/api/v1/products/{product.id}/digital-assets/",
            {"file": SimpleUploadedFile("Guide v1.pdf", FILE_BYTES), **data},
            format="multipart",
        )

    def test_upload_stores_the_file_privately_with_checksum_and_policy(self, upload, delete):
        response = self.upload(self.staff(), self.product, download_limit="", access_days="7")

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(body["name"], "Guide v1")
        self.assertIsNone(body["download_limit"])
        self.assertEqual(body["access_days"], 7)
        self.assertEqual(len(body["sha256"]), 64)
        key = upload.call_args.kwargs["key"]
        self.assertTrue(key.startswith(f"organizations/{self.org.id}/stores/{self.store.id}/"))
        self.assertTrue(key.endswith(".pdf"))
        self.assertNotIn("storage_key", body)

    def test_only_digital_products_and_managers_can_upload(self, upload, delete):
        mug = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=self.owner
        )
        self.assertEqual(self.upload(self.staff(), mug).status_code, 400)
        self.assertEqual(
            self.upload(self.staff(Membership.Role.VIEWER), self.product).status_code, 403
        )
        upload.assert_not_called()

    @override_settings(DIGITAL_MAX_FILE_MB=0)
    def test_too_large_file_is_rejected(self, upload, delete):
        self.assertEqual(self.upload(self.staff(), self.product).status_code, 400)
        upload.assert_not_called()

    def test_new_version_replaces_the_file_for_existing_buyers(self, upload, delete):
        order, token = self.paid_order()
        old_key = self.asset.storage_key

        with self.captureOnCommitCallbacks(execute=True):
            response = self.staff().post(
                f"/api/v1/products/digital-assets/{self.asset.id}/file/",
                {"file": SimpleUploadedFile("book-2.pdf", b"second edition")},
                format="multipart",
            )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["version"], 2)
        delete.assert_called_once_with(old_key)
        delivery = DigitalDelivery.objects.get(order=order)
        self.assertEqual(self.downloads(order, token).json()[0]["version"], 2)
        self.download(self.link(order, token, delivery).json()["url"])
        self.assertEqual(DownloadRecord.objects.get().asset_version, 2)

    def test_delete_archives_a_sold_file_and_buyers_keep_access(self, upload, delete):
        order, token = self.paid_order()
        unsold = self.make_asset("Draft")
        panel = self.staff()

        with self.captureOnCommitCallbacks(execute=True):
            sold = panel.delete(f"/api/v1/products/digital-assets/{self.asset.id}/")
            removed = panel.delete(f"/api/v1/products/digital-assets/{unsold.id}/")

        self.assertEqual(sold.json(), {"result": "archived"})
        self.assertEqual(removed.json(), {"result": "deleted"})
        delete.assert_called_once_with(unsold.storage_key)
        delivery = DigitalDelivery.objects.get(order=order)
        self.assertEqual(self.link(order, token, delivery).status_code, 200)
        # A new buyer does not get the archived file.
        second, _ = self.paid_order()
        self.assertFalse(DigitalDelivery.objects.filter(order=second).exists())

    def test_policy_update_does_not_change_what_was_sold(self, upload, delete):
        order, _ = self.paid_order()
        response = self.staff().patch(
            f"/api/v1/products/digital-assets/{self.asset.id}/",
            {"download_limit": 1, "name": "  "},
            format="json",
        )
        self.assertEqual(response.status_code, 400)  # blank name
        response = self.staff().patch(
            f"/api/v1/products/digital-assets/{self.asset.id}/",
            {"download_limit": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DigitalDelivery.objects.get(order=order).download_limit, 5)


class SignedWebhookSanityTests(DigitalTestCase):
    def test_unsigned_payment_webhook_grants_nothing(self):
        order, _ = self.place()
        body, _ = signed_event(order.payments.get(), "succeeded")
        response = self.client.post(
            WEBHOOK, body, content_type="application/json", HTTP_X_FAKE_SIGNATURE=sign(b"other")
        )
        drain()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(DigitalDelivery.objects.exists())
