"""Product attributes: definitions, allowed values, renames, storefront filters, pickers."""

from decimal import Decimal

from django.test import Client, TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Attribute, Price, Product, ProductVariant
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class AttributeTestCase(TestCase):
    """A store with T-shirts: sizes S/M/L and colours as variant attributes, a brand."""

    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shirts", slug="shirts", status=Store.Status.ACTIVE
        )
        self.panel = APIClient()
        self.panel.force_authenticate(user=self.owner)
        session = self.panel.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        self.url = f"/api/v1/stores/{self.store.id}/attributes/"

    def define(self, code, values, level="variant", **extra):
        response = self.panel.post(
            self.url,
            {
                "code": code,
                "name": code.title(),
                "level": level,
                "values": [{"value": v} for v in values],
                **extra,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def product(self, name, variants, attributes=None):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=name.lower().replace(" ", "-"),
            status=Product.Status.ACTIVE,
            attributes=attributes or {},
            created_by=self.owner,
        )
        for index, variant_attributes in enumerate(variants):
            variant = ProductVariant.objects.create(
                organization=self.org,
                product=product,
                sku=f"{product.slug}-{index}".upper(),
                attributes=variant_attributes,
            )
            Price.objects.create(
                organization=self.org, variant=variant, amount=Decimal("50.00"), currency="PLN"
            )
        return product


class DefinitionTests(AttributeTestCase):
    def test_attributes_keep_their_values_in_order(self):
        self.define("size", ["S", "M", "L"])

        listed = self.panel.get(self.url).json()

        self.assertEqual([v["value"] for v in listed[0]["values"]], ["S", "M", "L"])

    def test_code_is_unique_and_fixed(self):
        created = self.define("size", ["S"])

        duplicate = self.panel.post(self.url, {"code": "size", "name": "Size 2"}, format="json")
        changed = self.panel.patch(f"{self.url}{created['id']}/", {"code": "other"}, format="json")

        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(changed.status_code, 400)

    def test_renaming_values_renames_them_on_variants_even_when_swapped(self):
        size = self.define("size", ["S", "M"])
        shirt = self.product("Shirt", [{"size": "S"}, {"size": "M"}])
        small, medium = size["values"]

        response = self.panel.patch(
            f"{self.url}{size['id']}/",
            {"values": [{"id": small["id"], "value": "M"}, {"id": medium["id"], "value": "S"}]},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        by_sku = {v.sku: v.attributes["size"] for v in shirt.variants.all()}
        self.assertEqual(by_sku, {"SHIRT-0": "M", "SHIRT-1": "S"})

    def test_a_used_value_or_attribute_cannot_be_deleted(self):
        size = self.define("size", ["S", "M"])
        self.product("Shirt", [{"size": "S"}])
        small = size["values"][0]

        drop_value = self.panel.patch(
            f"{self.url}{size['id']}/",
            {"values": [{"id": small["id"], "value": "S"}]},
            format="json",
        )
        drop_used = self.panel.patch(f"{self.url}{size['id']}/", {"values": []}, format="json")
        delete = self.panel.delete(f"{self.url}{size['id']}/")

        self.assertEqual(drop_value.status_code, 200)  # M was not used
        self.assertEqual(drop_used.status_code, 400)
        self.assertEqual(delete.status_code, 409)
        self.assertEqual(Attribute.objects.get().values.count(), 1)

    def test_only_catalog_managers_change_attributes(self):
        sales = User.objects.create_user(email="sales@example.com", password="x")
        Membership.objects.create(
            organization=self.org, user=sales, role=Membership.Role.SALES, status="active"
        )
        self.panel.force_authenticate(user=sales)

        self.assertEqual(self.panel.get(self.url).status_code, 200)
        self.assertEqual(self.panel.post(self.url, {"code": "x", "name": "X"}).status_code, 403)


class ValidationTests(AttributeTestCase):
    def setUp(self):
        super().setUp()
        self.define("size", ["S", "M"])
        self.define("brand", ["Acme"], level="product")
        self.shirt = self.product("Shirt", [])
        self.variants_url = f"/api/v1/products/{self.shirt.id}/variants/"

    def test_defined_values_are_checked_and_take_the_defined_case(self):
        good = self.panel.post(
            self.variants_url,
            {"sku": "A", "attributes": {"size": "m", "fit": "Slim"}},
            format="json",
        )
        bad = self.panel.post(
            self.variants_url, {"sku": "B", "attributes": {"size": "XXL"}}, format="json"
        )

        self.assertEqual(good.status_code, 201, good.data)
        self.assertEqual(good.data["attributes"], {"size": "M", "fit": "Slim"})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("choose one of S, M", str(bad.data))

    def test_levels_are_kept_apart(self):
        on_variant = self.panel.post(
            self.variants_url, {"sku": "C", "attributes": {"brand": "Acme"}}, format="json"
        )
        on_product = self.panel.patch(
            f"/api/v1/products/{self.shirt.id}/", {"attributes": {"brand": "acme"}}, format="json"
        )

        self.assertEqual(on_variant.status_code, 400)
        self.assertEqual(on_product.status_code, 200, on_product.data)
        self.assertEqual(on_product.data["attributes"], {"brand": "Acme"})


class StorefrontTests(AttributeTestCase):
    def setUp(self):
        super().setUp()
        self.define("size", ["S", "M", "L"])
        self.define("color", ["Red", "Blue"])
        self.define("brand", ["Acme", "Other"], level="product")
        self.define("material", ["Cotton"], filterable=False)
        self.product(
            "Red shirt",
            [{"size": "S", "color": "Red"}, {"size": "M", "color": "Red"}],
            {"brand": "Acme"},
        )
        self.product(
            "Blue shirt", [{"size": "L", "color": "Blue", "material": "Cotton"}], {"brand": "Other"}
        )
        self.product("Plain shirt", [{"size": "M"}])
        self.base = f"/api/v1/storefront/stores/{self.store.id}/products/"

    def names(self, query):
        return sorted(p["name"] for p in Client().get(self.base + query).json()["results"])

    def test_filters_any_value_of_one_attribute_and_all_attributes(self):
        self.assertEqual(self.names("?attr.size=M"), ["Plain shirt", "Red shirt"])
        self.assertEqual(self.names("?attr.size=S&attr.size=L"), ["Blue shirt", "Red shirt"])
        self.assertEqual(self.names("?attr.size=M&attr.color=Red"), ["Red shirt"])
        self.assertEqual(self.names("?attr.brand=Other"), ["Blue shirt"])

    def test_unknown_and_non_filterable_attributes_are_ignored(self):
        self.assertEqual(len(self.names("?attr.material=Cotton")), 3)
        self.assertEqual(len(self.names("?attr.nope=x")), 3)

    def test_facets_count_products_per_value(self):
        facets = {f["code"]: f["values"] for f in Client().get(self.base).json()["facets"]}

        self.assertEqual(
            facets["size"],
            [{"value": "S", "count": 1}, {"value": "M", "count": 2}, {"value": "L", "count": 1}],
        )
        self.assertEqual(
            facets["brand"], [{"value": "Acme", "count": 1}, {"value": "Other", "count": 1}]
        )
        self.assertNotIn("material", facets)

    def test_product_page_offers_the_variant_options_in_order(self):
        detail = Client().get(f"{self.base}red-shirt/").json()

        self.assertEqual(
            detail["options"],
            [
                {"code": "size", "name": "Size", "values": ["S", "M"]},
                {"code": "color", "name": "Color", "values": ["Red"]},
            ],
        )
        self.assertEqual(
            detail["attributes"], [{"code": "brand", "name": "Brand", "value": "Acme"}]
        )
