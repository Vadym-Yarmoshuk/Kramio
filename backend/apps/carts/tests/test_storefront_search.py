from django.test import TestCase

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Category, Product, ProductCategory, ProductVariant
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class StorefrontSearchTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.user = User.objects.create_user(email="owner@example.com", password="x")
        self.kitchen = self.category("Kitchen", "kitchen")
        self.mugs = self.category("Mugs", "mugs", parent=self.kitchen)
        self.garden = self.category("Garden", "garden")
        self.mug = self.product(
            "Blue mug", "blue-mug", "Stoneware, 300 ml", [self.mugs], "MUG-BLUE"
        )
        self.pot = self.product("Flower pot", "pot", "Clay pot for herbs", [self.garden], "POT-1")
        self.product("Old mug", "old-mug", "Blue", [self.mugs], "MUG-OLD", Product.Status.ARCHIVED)
        other_store = Store.objects.create(
            organization=self.org, name="Other", slug="other", status=Store.Status.ACTIVE
        )
        Product.objects.create(
            organization=self.org,
            store=other_store,
            name="Blue cup",
            slug="cup",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"

    def category(self, name, slug, parent=None):
        return Category.objects.create(
            organization=self.org, store=self.store, name=name, slug=slug, parent=parent
        )

    def product(self, name, slug, description, categories, sku, status=Product.Status.ACTIVE):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=slug,
            description=description,
            status=status,
            created_by=self.user,
        )
        ProductVariant.objects.create(organization=self.org, product=product, sku=sku)
        for category in categories:
            ProductCategory.objects.create(
                organization=self.org, product=product, category=category
            )
        return product

    def names(self, **params):
        response = self.client.get(f"{self.base}/products/", params)
        self.assertEqual(response.status_code, 200, response.content)
        return [product["name"] for product in response.json()["results"]]

    def test_search_matches_name_description_and_exact_sku(self):
        self.assertEqual(self.names(q="blue"), ["Blue mug"])  # not archived, not other store
        self.assertEqual(self.names(q="HERBS"), ["Flower pot"])
        self.assertEqual(self.names(q="pot-1"), ["Flower pot"])
        self.assertEqual(self.names(q="T-1"), [])  # a part of an SKU is not an SKU match
        self.assertEqual(self.names(q="nothing"), [])

    def test_category_filter_includes_subcategories(self):
        self.assertEqual(self.names(category="kitchen"), ["Blue mug"])
        self.assertEqual(self.names(category="mugs"), ["Blue mug"])
        self.assertEqual(self.names(category="garden", q="mug"), [])
        self.assertEqual(self.names(category="missing"), [])

    def test_archived_category_is_not_a_filter(self):
        self.garden.status = Category.Status.ARCHIVED
        self.garden.save()
        self.assertEqual(self.names(category="garden"), [])

    def test_categories_list_counts_active_products_with_subcategories(self):
        response = self.client.get(f"{self.base}/categories/")

        self.assertEqual(response.status_code, 200)
        counts = {row["slug"]: row["product_count"] for row in response.json()}
        self.assertEqual(counts, {"garden": 1, "kitchen": 1, "mugs": 1})
        mugs = next(row for row in response.json() if row["slug"] == "mugs")
        self.assertEqual(mugs["parent_id"], str(self.kitchen.id))

    def test_inactive_store_has_no_categories(self):
        self.store.status = Store.Status.DRAFT
        self.store.save()
        self.assertEqual(self.client.get(f"{self.base}/categories/").status_code, 404)
