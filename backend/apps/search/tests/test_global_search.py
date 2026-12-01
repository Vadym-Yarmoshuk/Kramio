"""Global search for the Ctrl+K window (plan U3.15)."""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Product
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class GlobalSearchTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com")
        self.org = self.organization("acme")
        self.other = self.organization("other")
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

        self.store = Store.objects.create(
            organization=self.org, name="Palarnia", slug="palarnia", status=Store.Status.ACTIVE
        )
        self.coffee = self.product(self.org, self.store, "Kawa Etiopia")
        self.product(self.org, self.store, "Kawa archiwalna", status=Product.Status.ARCHIVED)
        self.lukasz = Customer.objects.create(
            organization=self.org,
            email="lukasz@example.com",
            first_name="Łukasz",
            last_name="Kowal",
        )
        self.order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=self.lukasz,
            currency="PLN",
            shipping_total=Decimal("39.00"),  # no items: the total is the shipping
        )
        other_store = Store.objects.create(
            organization=self.other, name="Other", slug="other", status=Store.Status.ACTIVE
        )
        self.product(self.other, other_store, "Kawa Etiopia")
        Customer.objects.create(
            organization=self.other, email="lukasz.other@example.com", first_name="Łukasz"
        )

    def organization(self, slug):
        org = Organization.objects.create(name=slug.title(), slug=slug, status="active")
        Membership.objects.create(
            organization=org, user=self.user, role=Membership.Role.VIEWER, status="active"
        )
        return org

    def product(self, org, store, name, status=Product.Status.ACTIVE):
        return Product.objects.create(
            organization=org,
            store=store,
            name=name,
            slug=name.lower().replace(" ", "-"),
            status=status,
            created_by=self.user,
        )

    def search(self, q):
        response = self.client.get("/api/v1/search/", {"q": q})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_products_tolerate_typos_and_skip_archived_ones(self):
        found = self.search("kawa etiopa")["products"]

        self.assertEqual([p["name"] for p in found], ["Kawa Etiopia"])
        self.assertEqual(found[0]["id"], str(self.coffee.id))
        self.assertEqual(found[0]["store"], "Palarnia")
        self.assertEqual(self.search("archiwalna")["products"], [])

    def test_customers_by_name_without_polish_letters_or_by_email(self):
        for query in ("lukasz", "KOWAL", "lukasz@exa"):
            with self.subTest(query=query):
                customers = self.search(query)["customers"]
                self.assertEqual([c["id"] for c in customers], [str(self.lukasz.id)])
                self.assertEqual(customers[0]["name"], "Łukasz Kowal")

    def test_orders_by_number_or_customer(self):
        for query in (self.order.number[:6], "kowal"):
            with self.subTest(query=query):
                orders = self.search(query)["orders"]
                self.assertEqual([o["number"] for o in orders], [self.order.number])
                self.assertEqual(orders[0]["customer"], "Łukasz Kowal")
                self.assertEqual(orders[0]["total"], "39.00")

    def test_only_the_selected_organization_is_searched(self):
        results = self.search("etiopia")

        self.assertEqual(len(results["products"]), 1)
        self.assertEqual(len(self.search("lukasz")["customers"]), 1)

    def test_short_queries_return_nothing(self):
        self.assertEqual(self.search("k"), {"orders": [], "products": [], "customers": []})

    def test_at_most_five_of_each(self):
        for index in range(7):
            self.product(self.org, self.store, f"Kawa {index}")

        self.assertEqual(len(self.search("kawa")["products"]), 5)
