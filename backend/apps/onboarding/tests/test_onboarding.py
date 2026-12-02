"""The getting-started checklist (plan U3.17)."""

from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity.models import ActivityEntry
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.checkout.models import ShippingMethod
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.onboarding.services import STEPS, checklist
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.payments import providers
from backend.apps.payments.providers.bank_transfer import BankTransferProvider
from backend.apps.payments.providers.fake import FakeOnlineProvider
from backend.apps.stores.models import Store

URL = "/api/v1/onboarding/"


class OnlineProvider(providers.PaymentProvider):
    code = "online_test"
    label = "Online"

    def start(self, payment):
        return providers.PaymentStart()

    def payment_deadline(self, payment):
        return payment.created_at


class OnboardingTestCase(TestCase):
    def setUp(self):
        # Only the Core providers: installed modules (e.g. a Pro gateway) must not count.
        core = {p.code: p for p in (BankTransferProvider(), FakeOnlineProvider())}
        registry = mock.patch.dict(providers._REGISTRY, core, clear=True)
        registry.start()
        self.addCleanup(registry.stop)
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.viewer = self.member("viewer@example.com", Membership.Role.VIEWER)
        self.store = Store.objects.create(organization=self.org, name="Shop", slug="shop")

    def member(self, email, role):
        user = User.objects.create_user(email=email)
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def done(self):
        return {key for key, value in checklist(self.store).items() if value}

    def product(self, *, product_type=Product.Type.PHYSICAL, currency="PLN", stock=5):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Mug",
            slug=f"mug-{Product.objects.count()}",
            product_type=product_type,
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku=f"MUG-{Product.objects.count()}"
        )
        Price.objects.create(
            organization=self.org, variant=variant, amount=Decimal("10.00"), currency=currency
        )
        if stock:
            warehouse, _ = Warehouse.objects.get_or_create(
                organization=self.org, slug="main", defaults={"name": "Main"}
            )
            StockItem.objects.create(
                organization=self.org, warehouse=warehouse, variant=variant, quantity=stock
            )
        return product


class StepTests(OnboardingTestCase):
    def test_a_new_store_with_sample_settings_has_nothing_done(self):
        self.assertEqual(list(checklist(self.store)), list(STEPS))
        self.assertEqual(self.done(), set())

    def test_an_active_store(self):
        self.store.status = Store.Status.ACTIVE
        self.store.save()

        self.assertEqual(self.done(), {"store"})

    def test_a_product_counts_only_when_a_buyer_can_buy_it(self):
        self.product(stock=0)
        self.product(currency="EUR")
        draft = self.product()
        draft.status = Product.Status.DRAFT
        draft.save()
        self.assertNotIn("product", self.done())

        self.product()
        self.assertIn("product", self.done())

    def test_reserved_stock_is_not_available(self):
        product = self.product(stock=2)
        StockItem.objects.filter(variant__product=product).update(reserved_quantity=2)

        self.assertNotIn("product", self.done())

    def test_a_digital_product_needs_no_stock(self):
        self.product(product_type=Product.Type.DIGITAL, stock=0)

        self.assertIn("product", self.done())

    def test_the_sample_bank_account_is_not_a_payment_method(self):
        settings_row = checkout_settings(self.store)
        self.assertNotIn("payment", self.done())

        settings_row.bank_account = "PL61 1090 1014 0000 0712 1981 2874"
        settings_row.save()
        self.assertIn("payment", self.done())

        settings_row.bank_transfer_enabled = False
        settings_row.save()
        self.assertNotIn("payment", self.done())

    @override_settings(CHECKOUT_FAKE_PAYMENTS=True)
    def test_the_test_gateway_is_not_a_payment_method(self):
        self.assertNotIn("payment", self.done())

    def test_an_online_gateway_is_a_payment_method(self):
        providers.register_provider(OnlineProvider())

        self.assertIn("payment", self.done())

    def test_the_sample_delivery_methods_do_not_count(self):
        checkout_settings(self.store)
        self.assertNotIn("shipping", self.done())

        courier = ShippingMethod.objects.get(store=self.store, code="courier")
        courier.price = Decimal("14.99")
        courier.save()
        self.assertIn("shipping", self.done())

        courier.is_active = False
        courier.save()
        self.assertNotIn("shipping", self.done())

    def test_a_carrier_service_counts_as_own_delivery(self):
        checkout_settings(self.store)
        ShippingMethod.objects.filter(store=self.store, code="parcel_locker").update(
            carrier="inpost", service="locker"
        )

        self.assertIn("shipping", self.done())

    def test_a_store_of_digital_products_needs_no_delivery(self):
        self.product(product_type=Product.Type.DIGITAL, stock=0)
        self.assertIn("shipping", self.done())

        self.product()
        self.assertNotIn("shipping", self.done())

    def test_terms_and_the_first_order(self):
        settings_row = checkout_settings(self.store)
        settings_row.terms_url = "https://shop.example.com/terms"
        settings_row.save()
        customer = Customer.objects.create(organization=self.org, email="anna@example.com")
        Order.objects.create(
            organization=self.org, store=self.store, customer=customer, currency="PLN"
        )

        self.assertEqual(self.done(), {"terms", "first_order"})


class ApiTests(OnboardingTestCase):
    def test_every_member_reads_the_checklist(self):
        self.store.status = Store.Status.ACTIVE
        self.store.save()

        response = self.client_for(self.viewer).get(URL, {"store_id": str(self.store.id)})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body["dismissed"], body["completed"], body["total"]), (False, 1, 6))
        self.assertEqual(body["steps"][0], {"key": "store", "done": True})

    def test_an_unknown_or_invalid_store(self):
        client = self.client_for(self.owner)
        other = Organization.objects.create(name="Other", slug="other", status="active")
        foreign = Store.objects.create(organization=other, name="B", slug="b")

        self.assertEqual(client.get(URL, {"store_id": str(foreign.id)}).status_code, 404)
        self.assertEqual(client.get(URL, {"store_id": "nope"}).status_code, 400)

    def test_an_owner_hides_and_shows_the_checklist(self):
        client = self.client_for(self.owner)

        response = client.post(f"{URL}dismiss/", {"dismissed": True}, format="json")
        self.assertEqual(response.json(), {"dismissed": True})
        body = client.get(URL, {"store_id": str(self.store.id)}).json()
        self.assertTrue(body["dismissed"])
        entry = ActivityEntry.objects.get(organization=self.org)
        self.assertEqual(entry.changes, {"onboarding_dismissed": [False, True]})

        client.post(f"{URL}dismiss/", {"dismissed": False}, format="json")
        self.org.refresh_from_db()
        self.assertIsNone(self.org.onboarding_dismissed_at)

    def test_a_viewer_cannot_hide_the_checklist(self):
        response = self.client_for(self.viewer).post(
            f"{URL}dismiss/", {"dismissed": True}, format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.org.refresh_from_db()
        self.assertIsNone(self.org.onboarding_dismissed_at)
