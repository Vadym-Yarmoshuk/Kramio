"""Cache of the public catalog with versions per organization and ETags (plan U2.8)."""

from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase

from backend.apps.accounts.models import User
from backend.apps.catalog import cache as catalog_cache
from backend.apps.catalog.attributes import save_values
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import (
    Attribute,
    AttributeValue,
    Category,
    Price,
    Product,
    ProductCategory,
    ProductVariant,
)
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class CatalogCacheTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        user = User.objects.create_user(email="owner@example.com")
        self.product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name="Coffee",
            slug="coffee",
            status=Product.Status.ACTIVE,
            created_by=user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=self.product, sku="COFFEE-1"
        )
        self.price = Price.objects.create(
            organization=self.org, variant=self.variant, amount=Decimal("10.00"), currency="PLN"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.stock = StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=5
        )
        self.base = f"/api/v1/storefront/stores/{self.store.id}"

    def get(self, path="/products/", **headers):
        return self.client.get(f"{self.base}{path}", headers=headers)

    def first_result(self):
        return self.get().json()["results"][0]

    def test_the_second_request_comes_from_the_cache(self):
        first = self.get()
        with self.assertNumQueries(1):  # only the store lookup
            second = self.get()

        self.assertEqual(first["X-Catalog-Cache"], "miss")
        self.assertEqual(second["X-Catalog-Cache"], "hit")
        self.assertEqual(first.content, second.content)
        self.assertEqual(first["ETag"], second["ETag"])
        self.assertEqual(second["Cache-Control"], "public, no-cache")

    def test_an_unchanged_answer_is_304_without_a_body(self):
        etag = self.get()["ETag"]

        response = self.get(**{"If-None-Match": etag})
        weak = self.get(**{"If-None-Match": f'"other", W/{etag}'})

        self.assertEqual(response.status_code, 304)
        self.assertEqual(response.content, b"")
        self.assertEqual(response["ETag"], etag)
        self.assertEqual(weak.status_code, 304)
        self.assertEqual(self.get(**{"If-None-Match": '"old"'}).status_code, 200)

    def test_every_kind_of_change_shows_at_once(self):
        etag = self.get()["ETag"]
        changes = {
            "name": lambda: Product.objects.filter(pk=self.product.pk).first().save(),
            "price": lambda: (setattr(self.price, "amount", Decimal("12.00")), self.price.save()),
            "stock": lambda: (setattr(self.stock, "reserved_quantity", 5), self.stock.save()),
        }
        Product.objects.filter(pk=self.product.pk).update(name="Coffee beans")  # no signal
        for name, change in changes.items():
            with self.subTest(change=name):
                change()
                response = self.get()
                self.assertEqual(response["X-Catalog-Cache"], "miss")
                self.assertNotEqual(response["ETag"], etag)
                etag = response["ETag"]
        product = self.first_result()
        self.assertEqual(product["name"], "Coffee beans")
        self.assertEqual(product["variants"][0]["price"], "12.00")
        self.assertFalse(product["available"])  # all 5 reserved

    def test_categories_store_facts_and_product_pages_follow_changes(self):
        self.assertEqual(self.get("/categories/").json(), [])
        self.assertEqual(self.get("/").json()["tagline"], "")
        self.assertEqual(self.get("/products/coffee/").json()["name"], "Coffee")

        category = Category.objects.create(
            organization=self.org, store=self.store, name="Beans", slug="beans"
        )
        ProductCategory.objects.create(
            organization=self.org, product=self.product, category=category
        )
        self.store.tagline = "Fresh"
        self.store.save()
        self.product.name = "Espresso"
        self.product.save()

        self.assertEqual(self.get("/categories/").json()[0]["product_count"], 1)
        self.assertEqual(self.get("/").json()["tagline"], "Fresh")
        self.assertEqual(self.get("/products/coffee/").json()["name"], "Espresso")

    def test_archiving_or_suspending_hides_the_product_at_once(self):
        self.get()
        self.product.status = Product.Status.ARCHIVED
        self.product.save()
        self.assertEqual(self.get().json()["results"], [])

        self.org.status = "suspended"
        self.org.save()
        self.assertEqual(self.get().status_code, 404)

    def test_each_query_has_its_own_entry(self):
        self.assertEqual(len(self.get("/products/?q=coffee").json()["results"]), 1)
        self.assertEqual(len(self.get("/products/?q=tea").json()["results"]), 0)
        self.assertEqual(self.get("/products/?q=coffee")["X-Catalog-Cache"], "hit")

    def test_other_organizations_keep_their_entries(self):
        other = Organization.objects.create(name="Other", slug="other", status="active")
        self.get()

        Store.objects.create(organization=other, name="X", slug="x", status=Store.Status.ACTIVE)

        self.assertEqual(self.get()["X-Catalog-Cache"], "hit")

    def test_errors_are_not_cached(self):
        missing = self.get("/products/tea/")
        self.assertEqual(missing.status_code, 404)
        self.assertNotIn("ETag", missing)
        self.assertEqual(self.get("/products/?page=0").status_code, 400)

    def test_the_version_rises_again_after_the_commit(self):
        before = catalog_cache.version(self.org.id)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            self.product.save()

        self.assertEqual(len(callbacks), 1)
        self.assertEqual(catalog_cache.version(self.org.id), before + 2)

    def test_a_lost_version_never_goes_back(self):
        before = catalog_cache.version(self.org.id)
        cache.delete(catalog_cache.VERSION_KEY.format(self.org.id))

        self.assertGreater(catalog_cache.version(self.org.id), before)

    def test_renaming_attribute_values_with_update_still_invalidates(self):
        size = Attribute.objects.create(
            organization=self.org, store=self.store, code="size", name="Size"
        )
        small = AttributeValue.objects.create(attribute=size, value="S", position=0)
        before = catalog_cache.version(self.org.id)

        save_values(size, [{"id": str(small.id), "value": "Small"}])  # only update()

        self.assertGreater(catalog_cache.version(self.org.id), before)

    def test_attribute_values_resolve_their_organization(self):
        size = Attribute.objects.create(
            organization=self.org, store=self.store, code="size", name="Size"
        )
        before = catalog_cache.version(self.org.id)

        AttributeValue.objects.create(attribute=size, value="M")

        self.assertGreater(catalog_cache.version(self.org.id), before)
