"""Bulk actions on products and orders (plan U3.14)."""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity.models import ActivityEntry
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy import limits


class BulkTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.membership = Membership.objects.create(
            organization=self.org, user=self.user, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.client = APIClient()
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def product(self, name, status=Product.Status.ACTIVE, prices=("10.00",), currency="PLN"):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=name.lower().replace(" ", "-"),
            status=status,
            created_by=self.user,
        )
        for index, amount in enumerate(prices):
            variant = ProductVariant.objects.create(
                organization=self.org, product=product, sku=f"{product.slug}-{index}".upper()
            )
            if amount is not None:
                Price.objects.create(
                    organization=self.org,
                    variant=variant,
                    amount=Decimal(amount),
                    currency=currency,
                )
        return product

    def post(self, url, data):
        response = self.client.post(url, data, format="json")
        return response


class ProductStatusTests(BulkTestCase):
    url = "/api/v1/products/bulk/status/"

    def test_each_product_changes_and_the_rest_is_reported(self):
        draft = self.product("Draft one", Product.Status.DRAFT)
        active = self.product("Active one")

        response = self.post(
            self.url, {"product_ids": [str(draft.id), str(active.id)], "status": "active"}
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["changed"], 1)
        self.assertEqual(
            response.json()["skipped"],
            [
                {
                    "id": str(active.id),
                    "title": "Active one",
                    "reason": "The product is already active.",
                }
            ],
        )
        draft.refresh_from_db()
        self.assertEqual(draft.status, Product.Status.ACTIVE)
        self.assertTrue(
            ActivityEntry.objects.filter(object_id=str(draft.id), action="updated").exists()
        )

    def test_bringing_products_back_from_the_archive_respects_the_plan_limit(self):
        archived = self.product("Old", Product.Status.ARCHIVED)

        def limit(organization, resource):
            if resource == limits.Resource.PRODUCTS:
                raise limits.LimitExceeded(resource, 1)

        limits.register_limit_checker(limit)
        try:
            response = self.post(self.url, {"product_ids": [str(archived.id)], "status": "draft"})
        finally:
            limits.unregister_limit_checker(limit)

        self.assertEqual(response.json()["changed"], 0)
        self.assertIn("plan", response.json()["skipped"][0]["reason"])
        archived.refresh_from_db()
        self.assertEqual(archived.status, Product.Status.ARCHIVED)

    def test_ids_of_other_organizations_are_only_counted(self):
        other = Organization.objects.create(name="Other", slug="other", status="active")
        other_store = Store.objects.create(organization=other, name="O", slug="o")
        foreign = Product.objects.create(
            organization=other,
            store=other_store,
            name="Theirs",
            slug="theirs",
            created_by=self.user,
        )

        response = self.post(self.url, {"product_ids": [str(foreign.id)], "status": "archived"})

        self.assertEqual(response.json(), {"changed": 0, "skipped": [], "not_found": 1})
        foreign.refresh_from_db()
        self.assertEqual(foreign.status, Product.Status.DRAFT)

    def test_limits_and_roles(self):
        too_many = [str(self.product("One").id)] + [
            f"00000000-0000-0000-0000-{index:012d}" for index in range(200)
        ]
        self.assertEqual(
            self.post(self.url, {"product_ids": too_many, "status": "draft"}).status_code, 400
        )
        self.assertEqual(
            self.post(self.url, {"product_ids": [], "status": "draft"}).status_code, 400
        )
        self.membership.role = Membership.Role.SALES
        self.membership.save()
        self.assertEqual(
            self.post(self.url, {"product_ids": too_many[:1], "status": "draft"}).status_code, 403
        )


class ProductPriceTests(BulkTestCase):
    url = "/api/v1/products/bulk/prices/"

    def amounts(self, product):
        return sorted(
            str(price.amount)
            for price in Price.objects.filter(variant__product=product, currency="PLN")
        )

    def test_a_percentage_changes_every_variant_and_rounds_to_cents(self):
        mug = self.product("Mug", prices=("10.00", "19.99"))

        response = self.post(
            self.url, {"product_ids": [str(mug.id)], "mode": "percent", "value": "-15"}
        )

        self.assertEqual(response.json()["changed"], 1)
        self.assertEqual(self.amounts(mug), ["16.99", "8.50"])  # 19.99 * 0.85 = 16.9915

    def test_half_cents_round_up(self):
        mug = self.product("Mug", prices=("10.15",))

        self.post(self.url, {"product_ids": [str(mug.id)], "mode": "percent", "value": "10"})

        self.assertEqual(self.amounts(mug), ["11.17"])  # 11.165, not the banker's 11.16

    def test_setting_an_amount_creates_missing_prices(self):
        mug = self.product("Mug", prices=("10.00", None))

        self.post(self.url, {"product_ids": [str(mug.id)], "mode": "set", "value": "25.00"})

        self.assertEqual(self.amounts(mug), ["25.00", "25.00"])

    def test_products_without_a_store_price_or_variants_are_reported(self):
        euro = self.product("Euro only", currency="EUR")
        empty = self.product("No variants", prices=())

        response = self.post(
            self.url,
            {"product_ids": [str(euro.id), str(empty.id)], "mode": "percent", "value": "10"},
        )

        reasons = {item["title"]: item["reason"] for item in response.json()["skipped"]}
        self.assertEqual(
            reasons,
            {
                "Euro only": "The product has no price in PLN.",
                "No variants": "The product has no active variants.",
            },
        )

    def test_values_out_of_range_are_refused(self):
        mug = self.product("Mug")
        for mode, value in (("percent", "-95"), ("percent", "1001"), ("set", "-1")):
            with self.subTest(mode=mode, value=value):
                response = self.post(
                    self.url, {"product_ids": [str(mug.id)], "mode": mode, "value": value}
                )
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.amounts(mug), ["10.00"])


class OrderStatusTests(BulkTestCase):
    url = "/api/v1/orders/bulk/status/"

    def order(self, status):
        customer = Customer.objects.get_or_create(organization=self.org, email="anna@example.com")[
            0
        ]
        return Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            status=status,
        )

    def test_allowed_changes_apply_and_blocked_ones_are_explained(self):
        draft = self.order(Order.Status.DRAFT)
        shipped = self.order(Order.Status.SHIPPED)

        response = self.post(
            self.url, {"order_ids": [str(draft.id), str(shipped.id)], "status": "cancelled"}
        )

        self.assertEqual(response.json()["changed"], 1)
        self.assertEqual(
            response.json()["skipped"],
            [
                {
                    "id": str(shipped.id),
                    "title": shipped.number,
                    "reason": "Cannot move an order from shipped to cancelled.",
                }
            ],
        )
        draft.refresh_from_db()
        shipped.refresh_from_db()
        self.assertEqual((draft.status, shipped.status), ("cancelled", "shipped"))
        self.assertTrue(draft.status_history.filter(to_status="cancelled").exists())

    def test_orders_of_other_organizations_are_only_counted(self):
        other = Organization.objects.create(name="Other", slug="other", status="active")
        other_store = Store.objects.create(organization=other, name="O", slug="o")
        customer = Customer.objects.create(organization=other, email="x@example.com")
        foreign = Order.objects.create(
            organization=other, store=other_store, customer=customer, currency="PLN"
        )

        response = self.post(self.url, {"order_ids": [str(foreign.id)], "status": "cancelled"})

        self.assertEqual(response.json(), {"changed": 0, "skipped": [], "not_found": 1})
        foreign.refresh_from_db()
        self.assertEqual(foreign.status, Order.Status.DRAFT)
