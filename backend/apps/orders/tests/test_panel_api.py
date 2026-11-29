"""API added for the MUI-based merchant panel: stats, order filters, pickers, store info."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class PanelApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.other_org = Organization.objects.create(name="Other", slug="other", status="active")
        Membership.objects.create(
            organization=self.org, user=self.user, role=Membership.Role.OWNER, status="active"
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
            created_by=self.user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="MUG-1"
        )
        Price.objects.create(
            organization=self.org, variant=self.variant, amount=Decimal("10.00"), currency="PLN"
        )
        self.alice = Customer.objects.create(
            organization=self.org, email="alice@example.com", first_name="Alice"
        )
        self.bob = Customer.objects.create(
            organization=self.org, email="bob@example.com", last_name="Builder"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def make_order(
        self, customer, *, quantity=1, status=Order.Status.CONFIRMED, days_ago=0, **extra
    ):
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            status=status,
            currency="PLN",
            **extra,
        )
        OrderItem.objects.create(
            order=order,
            variant=self.variant,
            product_name="Kubek",
            sku="MUG-1",
            quantity=quantity,
            unit_price=Decimal("10.00"),
        )
        if days_ago:
            Order.objects.filter(pk=order.pk).update(
                created_at=timezone.now() - timedelta(days=days_ago)
            )
        return order

    def test_stats_sum_revenue_and_compare_with_previous_period(self):
        self.make_order(self.alice, quantity=2, shipping_total=Decimal("5.00"))
        self.make_order(self.bob, quantity=1, payment_status=Order.PaymentStatus.PENDING)
        self.make_order(self.bob, status=Order.Status.DRAFT)  # not a sale
        self.make_order(self.bob, status=Order.Status.CANCELLED)  # not a sale
        self.make_order(self.alice, quantity=3, days_ago=10)  # previous 7-day period

        response = self.client.get(
            "/api/v1/orders/stats/", {"store_id": str(self.store.id), "days": 7}
        )

        self.assertEqual(response.status_code, 200, response.data)
        data = response.data
        self.assertEqual(data["currency"], "PLN")
        self.assertEqual(
            data["current"], {"orders": 2, "revenue": "35.00", "average_order_value": "17.50"}
        )
        self.assertEqual(data["previous"]["revenue"], "30.00")
        self.assertEqual(data["awaiting_payment"], 1)
        self.assertEqual(len(data["series"]), 7)
        self.assertEqual(data["series"][-1]["revenue"], "35.00")
        self.assertEqual(
            data["top_products"][0], {"product_name": "Kubek", "quantity": 3, "revenue": "30.00"}
        )

    def test_stats_subtract_order_discounts(self):
        self.make_order(
            self.alice,
            quantity=2,
            shipping_total=Decimal("5.00"),
            discount_code="TEN",
            discount_total=Decimal("3.00"),
        )

        response = self.client.get(
            "/api/v1/orders/stats/", {"store_id": str(self.store.id), "days": 7}
        )

        self.assertEqual(response.data["current"]["revenue"], "22.00")
        self.assertEqual(response.data["series"][-1]["revenue"], "22.00")
        # Product revenue stays at item prices (before order discounts).
        self.assertEqual(response.data["top_products"][0]["revenue"], "20.00")

    def test_stats_reject_a_store_of_another_organization(self):
        foreign = Store.objects.create(organization=self.other_org, name="X", slug="x")
        response = self.client.get("/api/v1/orders/stats/", {"store_id": str(foreign.id)})
        self.assertEqual(response.status_code, 404)

    def test_orders_list_is_paginated_and_filtered(self):
        paid = self.make_order(self.alice, payment_status=Order.PaymentStatus.PAID)
        self.make_order(self.bob, payment_status=Order.PaymentStatus.PENDING)
        self.make_order(self.bob, status=Order.Status.DRAFT)

        page = self.client.get("/api/v1/orders/", {"page_size": 2})
        self.assertEqual(page.data["count"], 3)
        self.assertEqual(len(page.data["results"]), 2)
        self.assertIsNotNone(page.data["next"])

        def ids(**params):
            return {row["id"] for row in self.client.get("/api/v1/orders/", params).data["results"]}

        self.assertEqual(ids(payment_status="paid"), {str(paid.id)})
        self.assertEqual(len(ids(status="draft")), 1)
        self.assertEqual(ids(search="alice@"), {str(paid.id)})
        self.assertEqual(ids(search="builder").__len__(), 2)
        self.assertEqual(ids(search=paid.number), {str(paid.id)})
        self.assertEqual(ids(search=paid.number[:6]), {str(paid.id)})
        self.assertEqual(ids(customer_id=str(self.alice.id)), {str(paid.id)})
        self.assertEqual(self.client.get("/api/v1/orders/", {"status": "bogus"}).status_code, 400)

    def test_order_detail_get_is_tenant_scoped(self):
        order = self.make_order(self.alice)
        response = self.client.get(f"/api/v1/orders/{order.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["number"], order.number)

        foreign_store = Store.objects.create(organization=self.other_org, name="X", slug="x")
        foreign_customer = Customer.objects.create(
            organization=self.other_org, email="x@example.com"
        )
        foreign = Order.objects.create(
            organization=self.other_org,
            store=foreign_store,
            customer=foreign_customer,
            currency="PLN",
        )
        self.assertEqual(self.client.get(f"/api/v1/orders/{foreign.id}/").status_code, 404)

    def test_inventory_variant_picker_lists_draft_and_active_products_of_the_organization(self):
        draft = Product.objects.create(
            organization=self.org, store=self.store, name="Nowy", slug="nowy", created_by=self.user
        )
        ProductVariant.objects.create(organization=self.org, product=draft, sku="NEW-1")
        foreign_store = Store.objects.create(organization=self.other_org, name="X", slug="x")
        foreign = Product.objects.create(
            organization=self.other_org,
            store=foreign_store,
            name="Obcy",
            slug="obcy",
            created_by=self.user,
        )
        ProductVariant.objects.create(organization=self.other_org, product=foreign, sku="FOREIGN")

        response = self.client.get("/api/v1/inventory/variants/")
        self.assertEqual({row["sku"] for row in response.data}, {"MUG-1", "NEW-1"})
        response = self.client.get("/api/v1/inventory/variants/", {"search": "now"})
        self.assertEqual([row["sku"] for row in response.data], ["NEW-1"])

    def test_public_store_info_only_for_active_stores(self):
        public = APIClient()
        response = public.get(f"/api/v1/storefront/stores/{self.store.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {key: response.json()[key] for key in ("id", "name", "currency", "locale")},
            {"id": str(self.store.id), "name": "Sklep", "currency": "PLN", "locale": "pl-PL"},
        )

        self.store.status = Store.Status.DRAFT
        self.store.save()
        self.assertEqual(public.get(f"/api/v1/storefront/stores/{self.store.id}/").status_code, 404)

    def test_product_slug_is_generated_from_the_name(self):
        response = self.client.post(
            "/api/v1/products/",
            {"store_id": str(self.store.id), "name": "Kubek Zielony"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["slug"], "kubek-zielony")
