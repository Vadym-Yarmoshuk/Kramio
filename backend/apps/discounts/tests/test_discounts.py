import uuid
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.checkout.tests.test_checkout import ADDRESS, deliver_inline
from backend.apps.discounts.models import DiscountCode
from backend.apps.discounts.services import discount_amount
from backend.apps.events import services as events
from backend.apps.events.models import OutboxEvent
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments.models import Payment
from backend.apps.stores.models import Store

NOT_VALID = "This discount code is not valid."


class DiscountTestCase(TestCase):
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
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Kubek",
            slug="kubek",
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
        StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=50
        )

    def code(self, code="TEN", kind=DiscountCode.Kind.PERCENT, value="10", store=None, **extra):
        store = store or self.store
        return DiscountCode.objects.create(
            organization=store.organization,
            store=store,
            code=code,
            kind=kind,
            value=Decimal(value),
            **extra,
        )


class DiscountAmountTests(TestCase):
    def make(self, kind, value):
        return DiscountCode(kind=kind, value=Decimal(value))

    def test_percent_is_rounded_half_up_to_the_cent(self):
        self.assertEqual(
            discount_amount(self.make("percent", "15"), Decimal("33.33")), Decimal("5.00")
        )
        self.assertEqual(
            discount_amount(self.make("percent", "12.5"), Decimal("0.20")), Decimal("0.03")
        )

    def test_amount_never_exceeds_the_items(self):
        self.assertEqual(
            discount_amount(self.make("amount", "50"), Decimal("120.00")), Decimal("50.00")
        )
        self.assertEqual(
            discount_amount(self.make("amount", "500"), Decimal("120.00")), Decimal("120.00")
        )

    def test_free_shipping_takes_nothing_off_the_items(self):
        self.assertEqual(
            discount_amount(self.make("free_shipping", "0"), Decimal("120.00")), Decimal("0.00")
        )


@override_settings(CHECKOUT_FAKE_PAYMENTS=True)
class CheckoutDiscountTests(DiscountTestCase):
    def setUp(self):
        super().setUp()
        self.base = f"/api/v1/storefront/stores/{self.store.id}"
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(f"{self.base}/cart/")
        self.csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def add(self, quantity=1):
        response = self.client.post(
            f"{self.base}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": quantity},
            content_type="application/json",
            **self.csrf,
        )
        self.assertIn(response.status_code, (200, 201), response.content)

    def check(self, code):
        return self.client.post(
            f"{self.base}/checkout/discount/",
            {"code": code},
            content_type="application/json",
            **self.csrf,
        )

    def place(self, email="anna@example.com", **overrides):
        data = {
            "email": email,
            "first_name": "Anna",
            "last_name": "Nowak",
            "shipping_method": "courier",
            "payment_method": "bank_transfer",
            "shipping_address": ADDRESS,
            "accept_terms": True,
            **overrides,
        }
        return self.client.post(
            f"{self.base}/checkout/",
            data,
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            **self.csrf,
        )

    def new_buyer(self):
        """A fresh browser with its own cart (the previous one became an order)."""
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(f"{self.base}/cart/")
        self.csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}
        self.add()

    def courier(self, options):
        return next(m for m in options["shipping_methods"] if m["code"] == "courier")

    # --- Checking a code --------------------------------------------------

    def test_percent_code_in_any_case_lowers_items_and_shows_new_totals(self):
        self.code("TEN", value="10")
        self.add()

        response = self.check(" ten ")

        self.assertEqual(response.status_code, 200, response.content)
        options = response.json()
        self.assertEqual(
            options["discount"],
            {"code": "TEN", "kind": "percent", "amount": "10.00", "free_shipping": False},
        )
        self.assertEqual(options["items_total"], "100.00")
        self.assertEqual(options["discount_total"], "10.00")
        self.assertEqual(self.courier(options)["cost"], "16.99")

    def test_free_shipping_threshold_uses_the_items_after_the_discount(self):
        self.code("FIFTY", kind=DiscountCode.Kind.AMOUNT, value="50")
        self.add(quantity=2)  # 200.00 reaches the 200.00 free shipping threshold

        options = self.check("FIFTY").json()

        self.assertEqual(options["discount_total"], "50.00")
        self.assertEqual(self.courier(options)["cost"], "16.99")

    def test_free_shipping_code_makes_every_method_free(self):
        self.code("SHIP", kind=DiscountCode.Kind.FREE_SHIPPING, value="0")
        self.add()

        options = self.check("SHIP").json()

        self.assertEqual(options["discount_total"], "0.00")
        self.assertTrue(options["discount"]["free_shipping"])
        self.assertEqual({m["cost"] for m in options["shipping_methods"]}, {"0.00"})

    def test_unknown_inactive_and_out_of_date_codes_get_the_same_answer(self):
        now = timezone.now()
        self.code("OFF", is_active=False)
        self.code("LATER", starts_at=now + timedelta(days=1))
        self.code("OVER", ends_at=now - timedelta(seconds=1))
        self.add()

        for code in ("NOPE", "OFF", "LATER", "OVER"):
            with self.subTest(code=code):
                response = self.check(code)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"discount_code": NOT_VALID})

    def test_code_of_another_store_is_not_valid(self):
        other = Store.objects.create(
            organization=self.org, name="Other", slug="other", status=Store.Status.ACTIVE
        )
        self.code("TEN", store=other)
        self.add()

        self.assertEqual(self.check("TEN").json(), {"discount_code": NOT_VALID})
        self.assertEqual(self.place(discount_code="TEN").status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_minimum_items_total(self):
        self.code("BIG", min_items_total=Decimal("150.00"))
        self.add()

        response = self.check("BIG")

        self.assertEqual(response.status_code, 400)
        self.assertIn("at least 150.00 PLN", response.json()["discount_code"])

    def test_empty_cart(self):
        self.code("TEN")

        self.assertEqual(self.check("TEN").status_code, 409)

    # --- Placing an order -------------------------------------------------

    def test_order_with_a_code_stores_the_discount_and_charges_less(self):
        discount = self.code("TEN", value="10")
        self.add()

        response = self.place(discount_code="ten")

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()["order"]
        self.assertEqual(body["discount_code"], "TEN")
        self.assertEqual(body["discount_total"], "10.00")
        # 100.00 - 10.00 + 16.99 shipping; VAT 23% is included in 106.99.
        self.assertEqual(body["total"], "106.99")
        self.assertEqual(body["tax_total"], "20.01")
        order = Order.objects.get()
        self.assertEqual(order.discount, discount)
        self.assertEqual(Payment.objects.get(order=order).amount, Decimal("106.99"))
        event = OutboxEvent.objects.get(event_type="order.placed")
        self.assertEqual(event.payload["discount_total"], "10.00")

        events.dispatch_pending(enqueue=deliver_inline)
        self.assertIn("- Discount (TEN): -10.00 PLN", mail.outbox[0].body)

    def test_order_with_a_bad_code_is_refused_without_side_effects(self):
        self.add()

        response = self.place(discount_code="NOPE")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"discount_code": NOT_VALID})
        self.assertFalse(Order.objects.exists())

    def test_usage_limit_counts_orders_that_are_not_cancelled(self):
        self.code("ONCE", usage_limit=1)
        self.add()
        self.assertEqual(self.place(discount_code="ONCE").status_code, 201)

        self.new_buyer()
        response = self.place(email="other@example.com", discount_code="ONCE")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"discount_code": "This discount code has been used up."})

        # An unpaid order that expires (cancelled) gives the use back.
        Order.objects.update(status=Order.Status.CANCELLED)
        self.assertEqual(
            self.place(email="other@example.com", discount_code="ONCE").status_code, 201
        )

    def test_per_customer_limit_uses_the_email(self):
        self.code("HELLO", usage_limit_per_customer=1)
        self.add()
        self.assertEqual(self.place(discount_code="HELLO").status_code, 201)

        self.new_buyer()
        response = self.place(email="Anna@Example.com", discount_code="HELLO")
        self.assertEqual(
            response.json(), {"discount_code": "You have already used this discount code."}
        )
        self.assertEqual(
            self.place(email="ben@example.com", discount_code="HELLO").status_code, 201
        )

    def test_guest_order_page_shows_the_discount(self):
        self.code("TEN")
        self.add()
        created = self.place(discount_code="TEN").json()

        response = self.client.get(
            f"{self.base}/orders/{created['order']['id']}/",
            HTTP_X_ORDER_TOKEN=created["access_token"],
        )

        self.assertEqual(response.json()["discount_total"], "10.00")
        self.assertEqual(response.json()["discount_code"], "TEN")


class PanelDiscountCodeTests(DiscountTestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        self.url = f"/api/v1/stores/{self.store.id}/discount-codes/"

    def test_create_normalizes_the_code_and_refuses_a_duplicate_in_any_case(self):
        response = self.client.post(
            self.url, {"code": "summer-10", "kind": "percent", "value": "10"}, format="json"
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["code"], "SUMMER-10")
        self.assertEqual(response.data["times_used"], 0)
        duplicate = self.client.post(
            self.url, {"code": "Summer-10", "kind": "amount", "value": "5"}, format="json"
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_values_are_checked_for_the_kind(self):
        cases = [
            ({"code": "A", "kind": "percent", "value": "120"}, "value"),
            ({"code": "B", "kind": "percent"}, "value"),
            ({"code": "C", "kind": "amount", "value": "0"}, "value"),
            ({"code": "D E", "kind": "amount", "value": "5"}, "code"),
            (
                {
                    "code": "F",
                    "kind": "amount",
                    "value": "5",
                    "starts_at": "2026-12-10T00:00:00Z",
                    "ends_at": "2026-12-01T00:00:00Z",
                },
                "ends_at",
            ),
        ]
        for body, field in cases:
            with self.subTest(body=body):
                response = self.client.post(self.url, body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)

    def test_free_shipping_ignores_the_value(self):
        response = self.client.post(
            self.url, {"code": "SHIP", "kind": "free_shipping", "value": "30"}, format="json"
        )

        self.assertEqual(response.data["value"], "0.00")

    def test_list_counts_uses_without_cancelled_orders(self):
        discount = self.code("TEN")
        customer = self.org.customers.create(email="a@example.com")
        for status in (Order.Status.CONFIRMED, Order.Status.COMPLETED, Order.Status.CANCELLED):
            Order.objects.create(
                organization=self.org,
                store=self.store,
                customer=customer,
                currency="PLN",
                status=status,
                discount=discount,
            )

        response = self.client.get(self.url)

        self.assertEqual(response.data[0]["times_used"], 2)

    def test_used_code_cannot_be_deleted_but_can_be_turned_off(self):
        used, unused = self.code("USED"), self.code("UNUSED")
        customer = self.org.customers.create(email="a@example.com")
        Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            discount=used,
        )

        self.assertEqual(self.client.delete(f"{self.url}{used.id}/").status_code, 409)
        self.assertEqual(self.client.delete(f"{self.url}{unused.id}/").status_code, 204)
        response = self.client.patch(f"{self.url}{used.id}/", {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["is_active"])

    def test_sales_role_cannot_change_codes(self):
        seller = User.objects.create_user(email="sales@example.com", password="x")
        Membership.objects.create(
            organization=self.org,
            user=seller,
            role=Membership.Role.SALES,
            status=Membership.Status.ACTIVE,
        )
        self.client.force_authenticate(user=seller)

        response = self.client.post(
            self.url, {"code": "X", "kind": "percent", "value": "10"}, format="json"
        )

        self.assertEqual(response.status_code, 403)
