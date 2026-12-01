"""Product search with typos, Polish letters and ranking; sorting (plan U2.9)."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class SearchTestCase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.user = User.objects.create_user(email="owner@example.com")
        Membership.objects.create(
            organization=self.org, user=self.user, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Palarnia", slug="palarnia", status=Store.Status.ACTIVE
        )
        self.created = timezone.now()
        self.add("Kawa Etiopia", "KAWA-ET", "39.00", "Ziarna z regionu Sidamo")
        self.add("Kawa Kolumbia", "KAWA-KO", "49.00", "Ziarna, średnie palenie")
        self.add("Filtry do kawy", "FILTR-1", "12.00", "Papierowe filtry")
        self.add("Żółta herbata", "HERB-1", "19.00", "Liściasta")
        self.add("Młynek ręczny", "MLYN-1", "149.00", "Do kawy i przypraw")
        self.add("Dzbanek", "DZB-1", None, "Szklany")  # no price in PLN
        other = Organization.objects.create(name="Other", slug="other", status="active")
        other_store = Store.objects.create(
            organization=other, name="Other", slug="other", status=Store.Status.ACTIVE
        )
        Product.objects.create(
            organization=other,
            store=other_store,
            name="Kawa Etiopia",
            slug="kawa-etiopia",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )

    def add(self, name, sku, price, description=""):
        self.created += timedelta(minutes=1)
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=name,
            slug=sku.lower(),
            description=description,
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        Product.objects.filter(pk=product.pk).update(created_at=self.created)
        variant = ProductVariant.objects.create(organization=self.org, product=product, sku=sku)
        if price is not None:
            Price.objects.create(
                organization=self.org, variant=variant, amount=Decimal(price), currency="PLN"
            )
        return product


class StorefrontSearchTests(SearchTestCase):
    def names(self, status=200, **params):
        response = self.client.get(f"/api/v1/storefront/stores/{self.store.id}/products/", params)
        self.assertEqual(response.status_code, status, response.content)
        return [product["name"] for product in response.json()["results"]] if status == 200 else []

    def test_a_typo_still_finds_the_product(self):
        self.assertEqual(self.names(q="kawa etiopa")[0], "Kawa Etiopia")
        self.assertEqual(self.names(q="kolumbja")[0], "Kawa Kolumbia")

    def test_polish_letters_and_case_do_not_matter(self):
        for query in ("zolta", "ŻÓŁTA", "zółta herbata"):
            with self.subTest(query=query):
                self.assertEqual(self.names(q=query), ["Żółta herbata"])
        self.assertEqual(self.names(q="mlynek"), ["Młynek ręczny"])
        self.assertEqual(self.names(q="srednie"), ["Kawa Kolumbia"])  # in the description

    def test_best_matches_come_first(self):
        found = self.names(q="kawa")

        # Names that start with the query, then a name that contains it, then the
        # description only ("Do kawy i przypraw" says "kawy", which is not "kawa").
        self.assertEqual(found[:2], ["Kawa Etiopia", "Kawa Kolumbia"])
        self.assertLess(found.index("Kawa Kolumbia"), found.index("Filtry do kawy"))

    def test_an_exact_sku_is_the_first_result(self):
        self.assertEqual(self.names(q="kawa-ko")[0], "Kawa Kolumbia")
        # The SKU beats names that start with the query.
        self.add("Zestaw prezentowy", "KAWA", "99.00")
        self.assertEqual(self.names(q="kawa")[0], "Zestaw prezentowy")

    def test_unrelated_and_short_queries_do_not_match_by_similarity(self):
        self.assertEqual(self.names(q="rower"), [])
        self.assertEqual(self.names(q="kwa"), [])  # 3 letters: only as text inside
        self.assertEqual(self.names(q="erb"), ["Żółta herbata"])

    def test_the_buyer_sorts_by_price_name_or_date(self):
        self.assertEqual(
            self.names(sort="price_asc"),
            [
                "Filtry do kawy",
                "Żółta herbata",
                "Kawa Etiopia",
                "Kawa Kolumbia",
                "Młynek ręczny",
                "Dzbanek",
            ],
        )
        self.assertEqual(self.names(sort="price_desc")[:2], ["Młynek ręczny", "Kawa Kolumbia"])
        self.assertEqual(self.names(sort="price_desc")[-1], "Dzbanek")  # no price: last
        self.assertEqual(self.names(sort="newest")[0], "Dzbanek")
        self.assertEqual(
            self.names(sort="name"),
            [
                "Dzbanek",
                "Filtry do kawy",
                "Kawa Etiopia",
                "Kawa Kolumbia",
                "Młynek ręczny",
                "Żółta herbata",
            ],
        )
        self.assertEqual(self.names(sort="relevance"), self.names())  # no query: by name
        self.assertEqual(self.names(q="kawa", sort="price_desc")[0], "Kawa Kolumbia")

    def test_an_unknown_sort_is_refused(self):
        self.names(status=400, sort="cheapest; drop table")


class PanelSearchTests(SearchTestCase):
    def setUp(self):
        super().setUp()
        self.panel = APIClient()
        self.panel.force_login(self.user)
        session = self.panel.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def names(self, search):
        response = self.panel.get("/api/v1/products/", {"search": search})
        self.assertEqual(response.status_code, 200, response.content)
        return [product["name"] for product in response.json()["results"]]

    def test_the_panel_finds_products_the_same_way(self):
        self.assertEqual(self.names("kawa etiopa")[0], "Kawa Etiopia")
        self.assertEqual(self.names("zolta"), ["Żółta herbata"])
        self.assertEqual(self.names("filtr-1"), ["Filtry do kawy"])  # exact SKU

    def test_the_panel_still_matches_slugs_and_never_other_organizations(self):
        self.assertEqual(self.names("mlyn-"), ["Młynek ręczny"])  # part of the slug
        self.assertEqual(len([name for name in self.names("etiopia") if name == "Kawa Etiopia"]), 1)
