import json
import re
import tempfile
from decimal import Decimal
from pathlib import Path

from django.test import Client, TestCase, override_settings

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductImage, ProductVariant
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store

TEMPLATE = (
    '<!doctype html>\n<html lang="en">\n  <head>\n    <meta charset="UTF-8" />\n'
    '    <title>Store</title>\n  </head>\n  <body>\n    <div id="root"></div>\n'
    '    <script type="module" src="/assets/storefront.js"></script>\n  </body>\n</html>\n'
)
SHOP = "https://shop.example.com"


def json_ld(html: str) -> dict:
    match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert match, "no JSON-LD block"
    return json.loads(match.group(1))


def meta(html: str, key: str) -> str | None:
    match = re.search(rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)">', html)
    return match.group(1) if match else None


class StorefrontPagesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template_dir = tempfile.TemporaryDirectory()
        cls.template = Path(cls.template_dir.name) / "storefront.html"
        cls.template.write_text(TEMPLATE, encoding="utf-8")
        cls.settings = override_settings(
            STOREFRONT_HTML_URL=str(cls.template),
            STOREFRONT_HTML_CACHE_SECONDS=0,
            STOREFRONT_BASE_URL=SHOP,
            APP_BASE_URL="https://app.example.com",
            PLATFORM_HOSTS=["shop.example.com", "app.example.com"],
        )
        cls.settings.enable()

    @classmethod
    def tearDownClass(cls):
        cls.settings.disable()
        cls.template_dir.cleanup()
        super().tearDownClass()

    def setUp(self):
        self.organization = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.store = Store.objects.create(
            organization=self.organization,
            name="Acme Coffee",
            slug="acme-coffee",
            default_currency="PLN",
            default_locale="pl",
            tagline="Fresh coffee from Warsaw.",
            status=Store.Status.ACTIVE,
        )
        self.user = User.objects.create_user(email="owner@example.com", password="test-pass")
        self.warehouse = Warehouse.objects.create(
            organization=self.organization, name="Main", slug="main"
        )
        self.product = self.make_product("Brazil Santos", "brazil-santos", [("BR-250", "39.00", 5)])
        ProductImage.objects.create(
            organization=self.organization,
            product=self.product,
            storage_key="test/brazil.png",
            original_filename="brazil.png",
            content_type="image/png",
            size_bytes=4,
            width=800,
            height=800,
            created_by=self.user,
        )
        self.client = Client(HTTP_HOST="shop.example.com")

    def make_product(self, name, slug, variants, status=Product.Status.ACTIVE, description=""):
        product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name=name,
            slug=slug,
            description=description or f"{name} description.",
            status=status,
            created_by=self.user,
        )
        for sku, amount, stock in variants:
            variant = ProductVariant.objects.create(
                organization=self.organization, product=product, sku=sku
            )
            Price.objects.create(
                organization=self.organization,
                variant=variant,
                amount=Decimal(amount),
                currency="PLN",
            )
            StockItem.objects.create(
                organization=self.organization,
                warehouse=self.warehouse,
                variant=variant,
                quantity=stock,
            )
        return product

    def page(self, path):
        return self.client.get(f"/store/{self.store.id}/{path}")

    def test_store_home_has_title_description_and_canonical(self):
        response = self.page("")
        html = response.content.decode()

        self.assertEqual(response.status_code, 200)
        self.assertIn("<title>Acme Coffee</title>", html)
        self.assertEqual(html.count("<title>"), 1)
        self.assertIn('<html lang="pl"', html)
        self.assertEqual(meta(html, "description"), "Fresh coffee from Warsaw.")
        self.assertIn(f'<link rel="canonical" href="{SHOP}/store/{self.store.id}/">', html)
        self.assertEqual(json_ld(html)["@type"], "WebSite")
        self.assertIn('src="/assets/storefront.js"', html)  # the app still starts

    def test_product_page_has_open_graph_and_product_json_ld(self):
        html = self.page("product/brazil-santos").content.decode()
        data = json_ld(html)
        url = f"{SHOP}/store/{self.store.id}/product/brazil-santos"

        self.assertIn("<title>Brazil Santos – Acme Coffee</title>", html)
        self.assertEqual(meta(html, "og:type"), "product")
        self.assertEqual(meta(html, "og:url"), url)
        self.assertTrue(meta(html, "og:image").startswith(f"{SHOP}/api/v1/storefront/stores/"))
        self.assertEqual(meta(html, "product:price:amount"), "39.00")
        self.assertEqual(data["@type"], "Product")
        self.assertEqual(data["sku"], "BR-250")
        self.assertEqual(
            data["offers"],
            {
                "@type": "Offer",
                "price": "39.00",
                "priceCurrency": "PLN",
                "availability": "https://schema.org/InStock",
                "url": url,
            },
        )

    def test_products_with_variants_get_a_price_range(self):
        self.make_product("Hoodie", "hoodie", [("H-S", "199.00", 0), ("H-L", "219.00", 0)])

        offers = json_ld(self.page("product/hoodie").content.decode())["offers"]

        self.assertEqual(offers["@type"], "AggregateOffer")
        self.assertEqual((offers["lowPrice"], offers["highPrice"]), ("199.00", "219.00"))
        self.assertEqual(offers["availability"], "https://schema.org/OutOfStock")

    def test_merchant_text_cannot_break_out_of_tags(self):
        self.make_product(
            'Evil "</script><script>alert(1)</script>',
            "evil",
            [("EVIL-1", "1.00", 1)],
            description='<img src=x onerror="alert(1)">',
        )

        html = self.page("product/evil").content.decode()

        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn("<img src=x", html)
        self.assertEqual(html.count("</script>"), 2)  # JSON-LD and the app bundle
        self.assertEqual(json_ld(html)["name"], 'Evil "</script><script>alert(1)</script>')

    def test_hidden_products_and_stores_are_not_found(self):
        self.make_product("Draft", "draft", [("D-1", "1.00", 1)], status=Product.Status.DRAFT)

        draft = self.page("product/draft")
        missing = self.page("product/missing")
        self.store.status = Store.Status.DRAFT
        self.store.save()
        closed = self.page("")

        for response in (draft, missing, closed):
            self.assertEqual(response.status_code, 404)
            self.assertEqual(meta(response.content.decode(), "robots"), "noindex, nofollow")
        self.assertNotIn("Draft", draft.content.decode())

    def test_checkout_and_order_pages_are_not_indexed(self):
        for path in ("checkout", "order/123"):
            html = self.page(path).content.decode()
            self.assertEqual(meta(html, "robots"), "noindex, nofollow")

    def test_missing_template_answers_503(self):
        with override_settings(STOREFRONT_HTML_URL=str(self.template) + ".missing"):
            response = self.page("")

        self.assertEqual(response.status_code, 503)

    def test_robots_allows_the_storefront_and_blocks_the_panel(self):
        storefront = self.client.get("/robots.txt").content.decode()
        panel = Client(HTTP_HOST="app.example.com").get("/robots.txt").content.decode()

        self.assertIn("Allow: /store/", storefront)
        self.assertIn("Disallow: /store/*/checkout", storefront)
        self.assertIn(f"Sitemap: {SHOP}/sitemap.xml", storefront)
        self.assertEqual(panel, "User-agent: *\nDisallow: /\n")

    def test_sitemaps_list_active_stores_and_products_only(self):
        self.make_product("Draft", "draft", [("D-1", "1.00", 1)], status=Product.Status.DRAFT)
        Store.objects.create(
            organization=self.organization, name="Closed", slug="closed", status=Store.Status.DRAFT
        )

        index = self.client.get("/sitemap.xml").content.decode()
        store = self.client.get(f"/store/{self.store.id}/sitemap.xml").content.decode()

        self.assertEqual(index.count("<sitemap>"), 1)
        self.assertIn(f"<loc>{SHOP}/store/{self.store.id}/sitemap.xml</loc>", index)
        self.assertIn(f"<loc>{SHOP}/store/{self.store.id}/product/brazil-santos</loc>", store)
        self.assertNotIn("/product/draft", store)
