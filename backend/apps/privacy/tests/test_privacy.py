"""GDPR: export and erasure of a customer's data, retention jobs and access."""

import json
import uuid
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity.models import ActivityEntry
from backend.apps.buyers.models import BuyerAccount, BuyerAddress
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.digital.models import DigitalAsset, DigitalDelivery, DownloadRecord
from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
from backend.apps.invoices.models import Invoice
from backend.apps.orders.models import Customer, CustomerAddress, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.privacy.models import PrivacySettings
from backend.apps.privacy.services import anonymize_inactive_customers, clear_download_details
from backend.apps.stores.models import Store

ADDRESS = {
    "first_name": "Ann",
    "last_name": "Nowak",
    "line1": "Długa 1",
    "city": "Kraków",
    "postal_code": "30-001",
    "country_code": "PL",
    "phone": "+48 600 000 000",
}


class PrivacyTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role="owner", status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.panel = self.client_for(self.owner)
        self.customer = Customer.objects.create(
            organization=self.org,
            email="ann@example.com",
            first_name="Ann",
            last_name="Nowak",
            phone="+48 600 000 000",
        )
        CustomerAddress.objects.create(customer=self.customer, address_type="shipping", **ADDRESS)
        self.buyer = BuyerAccount.objects.create(subject="sub-1", email="ann@example.com")
        BuyerAddress.objects.create(organization=self.org, buyer=self.buyer, **ADDRESS)
        product = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=self.owner
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="MUG"
        )
        self.order = self.make_order(status=Order.Status.COMPLETED)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def make_order(self, status):
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=self.customer,
            currency="PLN",
            status=status,
            shipping_address=ADDRESS,
            billing_address=ADDRESS,
            buyer_tax_id="1234567890",
            buyer_account=self.buyer,
        )
        OrderItem.objects.create(
            order=order,
            variant=self.variant,
            product_name="Mug",
            sku="MUG",
            quantity=1,
            unit_price=Decimal("20.00"),
        )
        return order

    def delivery(self):
        asset = DigitalAsset.objects.create(
            organization=self.org,
            product=self.variant.product,
            name="Book",
            storage_key=f"assets/{uuid.uuid4()}",
            original_filename="book.pdf",
            content_type="application/pdf",
            size_bytes=1,
            sha256="0" * 64,
            created_by=self.owner,
        )
        return DigitalDelivery.objects.create(
            organization=self.org,
            order=self.order,
            order_item=self.order.items.get(),
            asset=asset,
        )

    def anonymize(self, client=None, email="ann@example.com"):
        return (client or self.panel).post(
            f"/api/v1/privacy/customers/{self.customer.id}/anonymize/",
            {"confirm_email": email},
            format="json",
        )


class ExportTests(PrivacyTestCase):
    def test_the_export_holds_the_customer_orders_and_addresses_and_is_logged(self):
        response = self.panel.get(f"/api/v1/privacy/customers/{self.customer.id}/export/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        data = json.loads(response.content)
        self.assertEqual(data["customer"]["email"], "ann@example.com")
        self.assertEqual(data["orders"][0]["number"], self.order.number)
        self.assertEqual(data["orders"][0]["shipping_address"]["city"], "Kraków")
        self.assertEqual(data["addresses"][0]["line1"], "Długa 1")
        self.assertEqual(data["saved_checkout_addresses"][0]["city"], "Kraków")
        entry = ActivityEntry.objects.get(action="exported")
        self.assertEqual((entry.object_id, entry.actor), (str(self.customer.id), self.owner))


class AnonymizeTests(PrivacyTestCase):
    def setUp(self):
        super().setUp()
        endpoint = WebhookEndpoint.objects.create(
            organization=self.org, url="https://8.8.8.8/x", events=["order.paid"], secret="s"
        )
        self.webhook = WebhookDelivery.objects.create(
            organization=self.org,
            endpoint=endpoint,
            event_id=uuid.uuid4(),
            event_type="order.paid",
            payload={
                "data": {
                    "object": {"id": str(self.order.id), "customer": {"email": "ann@example.com"}}
                }
            },
            status="succeeded",
        )
        delivery = self.delivery()
        DownloadRecord.objects.create(
            organization=self.org,
            delivery=delivery,
            asset_version=1,
            ip_network="10.0.0.0/24",
            user_agent="Firefox",
        )
        # A panel change of the customer: its entry holds the email.
        self.panel.patch(
            f"/api/v1/orders/customers/{self.customer.id}/", {"phone": "+48 700"}, format="json"
        )
        self.customer.refresh_from_db()
        self.assertTrue(
            ActivityEntry.objects.filter(object_type="orders.customer", action="updated").exists()
        )

    def test_personal_data_is_erased_everywhere_and_orders_stay(self):
        before = ActivityEntry.objects.count()
        response = self.anonymize()

        self.assertEqual(response.status_code, 200, response.data)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.email.endswith("@anonymized.invalid"))
        self.assertEqual((self.customer.last_name, self.customer.phone), ("", ""))
        self.assertIsNotNone(self.customer.anonymized_at)
        self.assertFalse(CustomerAddress.objects.exists())
        self.assertFalse(BuyerAddress.objects.exists())
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_address, {"country_code": "PL"})
        self.assertEqual((self.order.buyer_tax_id, self.order.buyer_account), ("", None))
        self.assertEqual(self.order.items.count(), 1)  # the sale stays
        record = DownloadRecord.objects.get()
        self.assertEqual((record.ip_network, record.user_agent), ("", ""))
        self.webhook.refresh_from_db()
        self.assertEqual(self.webhook.payload["data"]["object"]["customer"], {})
        everything = json.dumps(list(ActivityEntry.objects.values("changes", "object_repr")))
        self.assertNotIn("ann@example.com", everything)
        self.assertNotIn("+48 7", everything)
        # One entry of its own, nothing copied from the erased fields.
        self.assertEqual(ActivityEntry.objects.count(), before + 1)
        self.assertTrue(ActivityEntry.objects.filter(action="anonymized").exists())

    def test_invoices_are_kept_unchanged(self):
        invoice = Invoice.objects.create(
            organization=self.org,
            store=self.store,
            order=self.order,
            number="FV/1/2026",
            year=2026,
            sequence=1,
            issue_date=timezone.localdate(),
            sale_date=timezone.localdate(),
            locale="pl",
            currency="PLN",
            seller={},
            buyer={"name": "Ann Nowak"},
            lines=[],
            tax_breakdown=[],
            total_net=Decimal("16.26"),
            total_vat=Decimal("3.74"),
            total_gross=Decimal("20.00"),
        )

        self.anonymize()

        invoice.refresh_from_db()
        self.assertEqual(invoice.buyer, {"name": "Ann Nowak"})

    def test_open_orders_block_the_erasure(self):
        self.make_order(status=Order.Status.PROCESSING)

        response = self.anonymize()

        self.assertEqual(response.status_code, 409)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.email, "ann@example.com")

    def test_the_email_must_be_typed_to_confirm(self):
        response = self.anonymize(email="other@example.com")

        self.assertEqual(response.status_code, 400)
        self.customer.refresh_from_db()
        self.assertIsNone(self.customer.anonymized_at)

    def test_only_owners_and_admins(self):
        manager = User.objects.create_user(email="manager@example.com")
        Membership.objects.create(
            organization=self.org, user=manager, role="manager", status="active"
        )
        client = self.client_for(manager)

        self.assertEqual(self.anonymize(client=client).status_code, 403)
        self.assertEqual(
            client.get(f"/api/v1/privacy/customers/{self.customer.id}/export/").status_code, 403
        )


class RetentionTests(PrivacyTestCase):
    def test_inactive_customers_are_erased_only_when_the_organization_chose_it(self):
        Order.objects.filter(pk=self.order.pk).update(
            created_at=timezone.now() - timedelta(days=400)
        )
        row = PrivacySettings.objects.create(organization=self.org)  # off: no months
        self.assertEqual(anonymize_inactive_customers(), 0)

        row.anonymize_customers_after_months = 12
        row.save()
        self.assertEqual(anonymize_inactive_customers(), 1)
        self.customer.refresh_from_db()
        self.assertIsNotNone(self.customer.anonymized_at)

    def test_recent_customers_and_open_orders_are_kept(self):
        PrivacySettings.objects.create(organization=self.org, anonymize_customers_after_months=12)
        old = timezone.now() - timedelta(days=400)
        Order.objects.filter(pk=self.order.pk).update(created_at=old)
        open_order = self.make_order(status=Order.Status.SHIPPED)
        Order.objects.filter(pk=open_order.pk).update(created_at=old)

        self.assertEqual(anonymize_inactive_customers(), 0)

    def test_old_download_details_are_cleared(self):
        delivery = self.delivery()
        old = DownloadRecord.objects.create(
            organization=self.org, delivery=delivery, asset_version=1, ip_network="10.0.0.0/24"
        )
        DownloadRecord.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=91)
        )
        fresh = DownloadRecord.objects.create(
            organization=self.org, delivery=delivery, asset_version=1, ip_network="10.0.1.0/24"
        )

        self.assertEqual(clear_download_details(), 1)
        fresh.refresh_from_db()
        self.assertEqual(fresh.ip_network, "10.0.1.0/24")

    def test_settings_are_owner_only_and_bounded(self):
        response = self.panel.patch(
            "/api/v1/privacy/settings/", {"anonymize_customers_after_months": 24}, format="json"
        )
        too_short = self.panel.patch(
            "/api/v1/privacy/settings/", {"anonymize_customers_after_months": 1}, format="json"
        )

        self.assertEqual(response.data["anonymize_customers_after_months"], 24)
        self.assertEqual(response.data["activity_retention_days"], 365)
        self.assertEqual(too_short.status_code, 400)
