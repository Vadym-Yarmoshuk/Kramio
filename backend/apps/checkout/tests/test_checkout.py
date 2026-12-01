import uuid
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.carts.models import Cart
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.checkout.models import ShippingMethod
from backend.apps.checkout.serializers import valid_nip
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.checkout.tax import vat_included
from backend.apps.discounts.models import DiscountCode
from backend.apps.events import services as events
from backend.apps.events.models import OutboxEvent
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment
from backend.apps.stores.models import Store

ADDRESS = {
    "first_name": "Anna",
    "last_name": "Nowak",
    "line1": "ul. Testowa 1",
    "city": "Warszawa",
    "postal_code": "00-001",
    "country_code": "PL",
}


def deliver_inline(event, handler):
    events.process_delivery(event.id, handler.name)


@override_settings(CHECKOUT_FAKE_PAYMENTS=True)
class CheckoutTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(
            name="Acme", slug="acme", status=Organization.Status.ACTIVE
        )
        Membership.objects.create(
            organization=self.org,
            user=self.owner,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.store = Store.objects.create(
            organization=self.org, name="Sklep", slug="sklep", status=Store.Status.ACTIVE
        )
        self.assertEqual(self.store.default_currency, "PLN")
        self.variant = self.make_variant("Kubek", "MUG-1", Decimal("100.00"))
        self.ebook = self.make_variant("E-book", "EBOOK-1", Decimal("30.00"), digital=True)
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.stock = StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=5
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(f"{self.base}/cart/")
        self.csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def make_variant(self, name, sku, amount, digital=False):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=sku.lower(),
            status=Product.Status.ACTIVE,
            product_type=Product.Type.DIGITAL if digital else Product.Type.PHYSICAL,
            created_by=self.owner,
        )
        variant = ProductVariant.objects.create(organization=self.org, product=product, sku=sku)
        Price.objects.create(organization=self.org, variant=variant, amount=amount, currency="PLN")
        return variant

    def add(self, variant, quantity=1):
        response = self.client.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(variant.id), "quantity": quantity},
            content_type="application/json",
            **self.csrf,
        )
        self.assertIn(response.status_code, (200, 201), response.content)

    def payload(self, **overrides):
        data = {
            "email": "Anna@Example.com",
            "first_name": "Anna",
            "last_name": "Nowak",
            "phone": "+48 600 000 000",
            "shipping_method": "courier",
            "payment_method": "bank_transfer",
            "shipping_address": ADDRESS,
            "accept_terms": True,
        }
        data.update(overrides)
        return data

    def place(self, key=None, **overrides):
        return self.client.post(
            f"{self.base}/checkout/",
            self.payload(**overrides),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()),
            **self.csrf,
        )

    # --- Options and money ------------------------------------------------

    def test_vat_is_extracted_from_gross_amounts(self):
        self.assertEqual(vat_included(Decimal("123.00"), Decimal("23")), Decimal("23.00"))
        self.assertEqual(vat_included(Decimal("116.99"), Decimal("23")), Decimal("21.88"))
        self.assertEqual(vat_included(Decimal("108.00"), Decimal("8")), Decimal("8.00"))

    def test_options_show_shipping_costs_and_free_shipping_threshold(self):
        self.add(self.variant)
        options = self.client.get(f"{self.base}/checkout/options/").json()
        courier = next(m for m in options["shipping_methods"] if m["code"] == "courier")
        self.assertEqual(courier["cost"], "16.99")
        self.assertTrue(options["requires_shipping"])
        self.assertTrue(options["checkout_available"])
        self.assertIn("fake_online", [m["code"] for m in options["payment_methods"]])

        self.add(self.variant)  # 200.00 reaches the free shipping threshold
        options = self.client.get(f"{self.base}/checkout/options/").json()
        self.assertEqual(options["shipping_methods"][0]["cost"], "0.00")

    # --- Placing orders ---------------------------------------------------

    def make_book(self, rate="5"):
        """A product with its own VAT rate (the mug uses the store's 23%)."""
        book = self.make_variant("Book", "BOOK-1", Decimal("30.00"))
        book.product.vat_rate_percent = Decimal(rate)
        book.product.save()
        StockItem.objects.create(
            organization=self.org, warehouse=self.stock.warehouse, variant=book, quantity=5
        )
        return book

    def test_order_splits_vat_by_rate(self):
        DiscountCode.objects.create(
            organization=self.org, store=self.store, code="TEN", kind="percent", value=10
        )
        self.add(self.variant)
        self.add(self.make_book())

        options = self.client.get(f"{self.base}/checkout/options/").json()
        self.assertEqual(options["vat_rates"], ["23.00", "5.00"])

        response = self.place(discount_code="TEN")

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()["order"]
        self.assertEqual(body["total"], "133.99")  # 130.00 - 13.00 + 16.99
        self.assertEqual(body["tax_total"], "21.30")
        self.assertEqual([row["rate"] for row in body["tax_breakdown"]], ["23.00", "5.00"])
        order = Order.objects.get()
        self.assertEqual(
            {item.sku: item.tax_rate_percent for item in order.items.all()},
            {"MUG-1": Decimal("23.00"), "BOOK-1": Decimal("5.00")},
        )

        events.dispatch_pending(enqueue=deliver_inline)
        self.assertIn(
            "Razem: 133,99 PLN (w tym VAT: 21,30 PLN (23%: 20,01 PLN, 5%: 1,29 PLN))",
            mail.outbox[0].body,
        )

    def test_placed_order_keeps_its_rates_when_the_store_changes_them(self):
        self.add(self.make_book())
        self.assertEqual(self.place().status_code, 201)
        settings_row = checkout_settings(self.store)
        settings_row.vat_rate_percent = Decimal("8")
        settings_row.save()

        order = Order.objects.get()
        self.assertEqual(order.items.get().tax_rate_percent, Decimal("5.00"))
        # Shipping used the store rate at order time.
        self.assertEqual(
            order.tax_breakdown[0],
            {"rate": "23.00", "gross": "16.99", "net": "13.81", "vat": "3.18"},
        )

    def test_bank_transfer_checkout_reserves_stock_and_emails_instructions(self):
        self.add(self.variant)

        response = self.place()

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        order = Order.objects.get(pk=body["order"]["id"])
        self.assertEqual(order.status, Order.Status.CONFIRMED)
        self.assertEqual(order.source, Order.Source.CHECKOUT)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertEqual(body["order"]["total"], "116.99")
        self.assertEqual(body["order"]["tax_total"], "21.88")
        self.assertEqual(body["order"]["payment"]["type"], "bank_transfer")
        self.assertEqual(body["order"]["payment"]["title"], f"Order {order.number}")
        self.assertEqual(order.customer.email, "anna@example.com")
        self.assertEqual(order.shipping_address["city"], "Warszawa")
        self.assertEqual(Payment.objects.get(order=order).amount, Decimal("116.99"))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 1)
        self.assertEqual(Cart.objects.get().status, Cart.Status.CONVERTED)
        self.assertEqual(response.cookies[f"commerce_cart_{self.store.id.hex}"].value, "")

        events.dispatch_pending(enqueue=deliver_inline)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["anna@example.com"])
        self.assertIn(order.number, message.subject)
        self.assertIn("PL00 0000", message.body)
        self.assertIn("116,99 PLN", message.body)

    def test_repeated_request_with_same_key_returns_the_same_order(self):
        self.add(self.variant)
        key = uuid.uuid4()
        cookie_name = f"commerce_cart_{self.store.id.hex}"
        cart_token = self.client.cookies[cookie_name].value

        first = self.place(key)
        # Simulate a lost response: the browser never saw the cookie deletion and retries.
        self.client.cookies[cookie_name] = cart_token
        second = self.place(key)

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["order"]["id"], second.json()["order"]["id"])
        self.assertEqual(first.json()["access_token"], second.json()["access_token"])
        self.assertEqual(Order.objects.count(), 1)

    def test_same_key_from_another_cart_reveals_nothing(self):
        self.add(self.variant)
        key = uuid.uuid4()
        self.assertEqual(self.place(key).status_code, 201)

        other = Client(enforce_csrf_checks=True)
        other.get(f"{self.base}/cart/")
        csrf = {"HTTP_X_CSRFTOKEN": other.cookies["csrftoken"].value}
        other.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(self.ebook.id), "quantity": 1},
            content_type="application/json",
            **csrf,
        )
        response = other.post(
            f"{self.base}/checkout/",
            self.payload(),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(key),
            **csrf,
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("access_token", response.json())

    def test_digital_only_order_needs_no_shipping(self):
        self.add(self.ebook)

        response = self.place(
            shipping_method="", shipping_address=None, accept_digital_delivery=True
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["order"]["total"], "30.00")
        self.assertIsNone(response.json()["order"]["shipping_method"])

    def test_digital_products_need_consent_to_immediate_delivery(self):
        self.add(self.ebook)
        options = self.client.get(f"{self.base}/checkout/options/")
        self.assertTrue(options.json()["has_digital_items"])

        refused = self.place(shipping_method="", shipping_address=None)
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertIn("accept_digital_delivery", refused.json())
        self.assertFalse(Order.objects.exists())

        accepted = self.place(
            shipping_method="", shipping_address=None, accept_digital_delivery=True
        )
        order = Order.objects.get(pk=accepted.json()["order"]["id"])
        self.assertIsNotNone(order.digital_delivery_consent_at)

    @override_settings(CHECKOUT_MAX_UNITS_PER_ORDER=2)
    def test_one_order_cannot_reserve_more_than_the_item_cap(self):
        self.add(self.variant, quantity=3)

        response = self.place()

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("items", response.json())
        self.assertFalse(Order.objects.exists())

    def test_physical_orders_need_no_digital_consent(self):
        self.add(self.variant)
        response = self.place()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIsNone(Order.objects.get().digital_delivery_consent_at)

    def test_validation_errors(self):
        self.add(self.variant)
        cases = [
            ({"accept_terms": False}, "accept_terms"),
            ({"shipping_address": None}, "shipping_address"),
            ({"shipping_method": "drone"}, "shipping_method"),
            ({"payment_method": "cash"}, "payment_method"),
            ({"shipping_address": {**ADDRESS, "postal_code": "00001"}}, "shipping_address"),
            ({"shipping_address": {**ADDRESS, "country_code": "DE"}}, "shipping_address"),
            ({"invoice_requested": True, "buyer_tax_id": "1234567890"}, "buyer_tax_id"),
        ]
        for overrides, field in cases:
            with self.subTest(field=field, overrides=overrides):
                response = self.place(**overrides)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json())
        self.assertFalse(Order.objects.exists())

    def test_invoice_with_valid_nip_is_saved(self):
        self.assertTrue(valid_nip("1234563218"))
        self.add(self.variant)

        response = self.place(invoice_requested=True, buyer_tax_id="123-456-32-18")

        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get()
        self.assertTrue(order.invoice_requested)
        self.assertEqual(order.buyer_tax_id, "1234563218")

    def test_missing_idempotency_key_or_csrf_is_rejected(self):
        self.add(self.variant)
        response = self.client.post(
            f"{self.base}/checkout/", self.payload(), content_type="application/json", **self.csrf
        )
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            f"{self.base}/checkout/",
            self.payload(),
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(response.status_code, 403)

    def test_sold_out_cart_line_blocks_checkout_without_side_effects(self):
        self.add(self.variant, 3)
        self.stock.reserved_quantity = 4
        self.stock.save()

        response = self.place()

        self.assertEqual(response.status_code, 409)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OutboxEvent.objects.exists())
        self.assertEqual(Cart.objects.get().status, Cart.Status.ACTIVE)

    def test_store_settings_drive_checkout_and_orders_keep_a_snapshot(self):
        settings_row = checkout_settings(self.store)
        settings_row.vat_rate_percent = Decimal("8")
        settings_row.save()
        ShippingMethod.objects.filter(store=self.store, code="courier").update(
            name="Kurier DPD", price=Decimal("20.00"), free_from=None
        )
        self.add(self.variant)

        response = self.place()

        self.assertEqual(response.status_code, 201, response.content)
        order = Order.objects.get()
        self.assertEqual(order.shipping_method_name, "Kurier DPD")
        self.assertEqual(order.shipping_total, Decimal("20.00"))
        self.assertEqual(order.tax_rate_percent, Decimal("8"))
        self.assertEqual(order.tax_total, Decimal("8.89"))  # 120.00 * 8 / 108
        # Later changes to the store do not rewrite the order.
        ShippingMethod.objects.filter(store=self.store).delete()
        settings_row.vat_rate_percent = Decimal("23")
        settings_row.save()
        body = self.client.get(
            f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=response.json()["access_token"]
        ).json()
        self.assertEqual(body["shipping_method"], {"code": "courier", "name": "Kurier DPD"})
        self.assertEqual(body["vat_rate_percent"], "8")

    def test_any_store_currency_works_with_store_priced_shipping(self):
        self.store.default_currency = "EUR"
        self.store.save()
        Price.objects.filter(variant=self.variant).update(currency="EUR")
        self.add(self.variant)

        response = self.place()

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["order"]["currency"], "EUR")

    @override_settings(CHECKOUT_FAKE_PAYMENTS=False)
    def test_checkout_is_unavailable_without_payment_methods(self):
        settings_row = checkout_settings(self.store)
        settings_row.bank_transfer_enabled = False
        settings_row.save()
        self.add(self.variant)

        # No provider at all, also none from installed modules (e.g. Stripe in Pro).
        with mock.patch("backend.apps.payments.providers.available_providers", return_value=[]):
            options = self.client.get(f"{self.base}/checkout/options/").json()
            status_code = self.place().status_code
        self.assertFalse(options["checkout_available"])
        self.assertEqual(options["payment_methods"], [])
        self.assertEqual(status_code, 400)

    def test_inactive_shipping_method_and_unlisted_country_are_rejected(self):
        checkout_settings(self.store)  # seeds the default shipping methods
        ShippingMethod.objects.filter(store=self.store, code="courier").update(is_active=False)
        self.add(self.variant)
        options = self.client.get(f"{self.base}/checkout/options/").json()
        self.assertEqual([m["code"] for m in options["shipping_methods"]], ["parcel_locker"])
        self.assertEqual(self.place().status_code, 400)  # courier is inactive

        settings_row = checkout_settings(self.store)
        settings_row.shipping_countries = ["DE"]
        settings_row.save()
        self.assertEqual(self.place(shipping_method="parcel_locker").status_code, 400)

    # --- Guest order page and payments ------------------------------------

    def test_guest_order_page_requires_the_access_token(self):
        self.add(self.variant)
        body = self.place().json()
        url = f"{self.base}/orders/{body['order']['id']}/"

        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(url, HTTP_X_ORDER_TOKEN="wrong").status_code, 404)
        response = self.client.get(url, HTTP_X_ORDER_TOKEN=body["access_token"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["number"], body["order"]["number"])

    def simulate(self, body, result):
        return self.client.post(
            f"{self.base}/orders/{body['order']['id']}/simulate-payment/",
            {"result": result},
            content_type="application/json",
            HTTP_X_ORDER_TOKEN=body["access_token"],
            **self.csrf,
        )

    def test_simulated_online_payment_success_marks_order_paid_and_emails(self):
        self.add(self.variant)
        body = self.place(payment_method="fake_online").json()
        self.assertTrue(body["order"]["can_simulate_payment"])

        response = self.simulate(body, "succeeded")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["payment_status"], "paid")
        self.assertTrue(OutboxEvent.objects.filter(event_type="order.paid").exists())
        events.dispatch_pending(enqueue=deliver_inline)
        subjects = [message.subject for message in mail.outbox]
        self.assertTrue(any(subject.startswith("Otrzymaliśmy płatność") for subject in subjects))
        self.assertEqual(self.simulate(body, "succeeded").status_code, 409)

    def test_simulated_payment_failure_and_disabled_simulator(self):
        self.add(self.variant)
        body = self.place(payment_method="fake_online").json()

        self.assertEqual(self.simulate(body, "failed").json()["payment_status"], "failed")
        with override_settings(CHECKOUT_FAKE_PAYMENTS=False):
            self.assertEqual(self.simulate(body, "succeeded").status_code, 404)

    def test_merchant_marks_transfer_paid_before_fulfilment(self):
        self.add(self.variant)
        order_id = self.place().json()["order"]["id"]
        staff = APIClient()

        def login(role):
            user, created = User.objects.get_or_create(email=f"{role}@example.com")
            if created:
                Membership.objects.create(
                    organization=self.org, user=user, role=role, status=Membership.Status.ACTIVE
                )
            staff.force_authenticate(user=user)
            session = staff.session
            session["active_organization_id"] = str(self.org.id)
            session.save()

        login(Membership.Role.MANAGER)
        response = staff.patch(f"/api/v1/orders/{order_id}/", {"status": "processing"})
        self.assertEqual(response.status_code, 409)
        self.assertIn("Payment", response.data["detail"])

        login(Membership.Role.VIEWER)
        self.assertEqual(staff.post(f"/api/v1/orders/{order_id}/mark-paid/").status_code, 403)

        login(Membership.Role.ACCOUNTANT)
        response = staff.post(f"/api/v1/orders/{order_id}/mark-paid/", {"reference": "TX-1"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["payment_status"], "paid")
        self.assertEqual(Payment.objects.get().marked_paid_by.email, "accountant@example.com")

        login(Membership.Role.MANAGER)
        response = staff.patch(f"/api/v1/orders/{order_id}/", {"status": "processing"})
        self.assertEqual(response.status_code, 200, response.data)

    def test_cancelling_unpaid_order_releases_stock_and_cancels_payment(self):
        self.add(self.variant, 2)
        order_id = self.place().json()["order"]["id"]
        staff = APIClient()
        staff.force_authenticate(user=self.owner)
        session = staff.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

        response = staff.patch(f"/api/v1/orders/{order_id}/", {"status": "cancelled"})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["payment_status"], "cancelled")
        self.assertEqual(Payment.objects.get().status, Payment.Status.CANCELLED)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 0)
        self.assertEqual(staff.post(f"/api/v1/orders/{order_id}/mark-paid/").status_code, 409)
