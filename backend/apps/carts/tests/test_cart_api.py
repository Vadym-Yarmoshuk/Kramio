import hashlib
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import Client, TestCase
from django.utils import timezone

from backend.apps.accounts.models import User
from backend.apps.carts.models import Cart, CartItem
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductImage, ProductVariant
from backend.apps.organizations.models import Organization
from backend.apps.stores.models import Store


class GuestCartApiTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            name="Acme", slug="acme", status=Organization.Status.ACTIVE
        )
        self.other_organization = Organization.objects.create(
            name="Other", slug="other", status=Organization.Status.ACTIVE
        )
        self.store = Store.objects.create(
            organization=self.organization,
            name="Main Store",
            slug="main-store",
            default_currency="USD",
            status=Store.Status.ACTIVE,
        )
        self.other_store = Store.objects.create(
            organization=self.other_organization,
            name="Other Store",
            slug="other-store",
            default_currency="USD",
            status=Store.Status.ACTIVE,
        )
        user = User.objects.create_user(email="owner@example.com", password="test-pass")
        self.product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Coffee",
            slug="coffee",
            status=Product.Status.ACTIVE,
            created_by=user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.organization, product=self.product, sku="COFFEE-01"
        )
        self.price = Price.objects.create(
            organization=self.organization,
            variant=self.variant,
            amount=Decimal("12.50"),
            currency="USD",
        )
        self.warehouse = Warehouse.objects.create(
            organization=self.organization, name="Main", slug="main"
        )
        self.stock = StockItem.objects.create(
            organization=self.organization,
            warehouse=self.warehouse,
            variant=self.variant,
            quantity=50,
        )
        self.url = f"/api/v1/storefront/stores/{self.store.id}/cart/"
        self.client = Client(enforce_csrf_checks=True)

    def csrf_headers(self):
        self.client.get(self.url)
        return {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}

    def test_cart_cookie_is_httponly_and_only_token_hash_is_stored(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        cookie_name = f"commerce_cart_{self.store.id.hex}"
        cookie = response.cookies[cookie_name]
        self.assertTrue(cookie["httponly"])
        raw_token = cookie.value
        cart = Cart.objects.get(store=self.store)
        self.assertEqual(cart.guest_token_hash, hashlib.sha256(raw_token.encode()).hexdigest())
        self.assertNotEqual(cart.guest_token_hash, raw_token)

    def test_add_item_uses_server_price_and_merges_quantities(self):
        headers = self.csrf_headers()
        payload = {"variant_id": str(self.variant.id), "quantity": 2, "unit_price": "0.01"}
        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            payload,
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["subtotal"], "25.00")
        self.assertEqual(response.json()["items"][0]["unit_price"], "12.50")

        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 3},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["quantity"], 5)
        self.assertEqual(CartItem.objects.count(), 1)

    def test_mutation_requires_csrf_token(self):
        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(self.variant.id)},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Cart.objects.count(), 0)

    def test_other_tenant_variant_is_not_visible_through_storefront(self):
        other_product = Product.objects.create(
            organization=self.other_organization,
            store=self.other_store,
            name="Other item",
            slug="other-item",
            status=Product.Status.ACTIVE,
            created_by=User.objects.get(email="owner@example.com"),
        )
        other_variant = ProductVariant.objects.create(
            organization=self.other_organization, product=other_product, sku="OTHER-01"
        )
        Price.objects.create(
            organization=self.other_organization,
            variant=other_variant,
            amount=Decimal("5.00"),
            currency="USD",
        )
        headers = self.csrf_headers()

        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(other_variant.id), "quantity": 1},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_malformed_variant_id_returns_validation_error(self):
        headers = self.csrf_headers()
        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": "not-a-uuid", "quantity": 1},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 400)

    def test_update_and_delete_item_changes_the_guest_cart(self):
        headers = self.csrf_headers()
        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 2},
            content_type="application/json",
            **headers,
        )
        item_id = response.json()["items"][0]["id"]

        response = self.client.patch(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/{item_id}/",
            {"quantity": 4},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["subtotal"], "50.00")

        response = self.client.delete(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/{item_id}/",
            **headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])

    def test_expired_cart_is_marked_and_replaced(self):
        first_response = self.client.get(self.url)
        cookie_name = f"commerce_cart_{self.store.id.hex}"
        first_token = first_response.cookies[cookie_name].value
        old_cart = Cart.objects.get(store=self.store)
        old_cart.expires_at = timezone.now() - timedelta(seconds=1)
        old_cart.save(update_fields=("expires_at",))
        self.client.cookies[cookie_name] = first_token

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Cart.objects.get(pk=old_cart.pk).status, Cart.Status.EXPIRED)
        self.assertNotEqual(response.cookies[cookie_name].value, first_token)
        self.assertEqual(Cart.objects.filter(store=self.store).count(), 2)

    def test_cart_line_quantity_is_limited(self):
        headers = self.csrf_headers()
        response = self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 10000},
            content_type="application/json",
            **headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_public_catalog_lists_only_active_store_products_and_priced_variants(self):
        unpriced_product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Unpriced item",
            slug="unpriced-item",
            status=Product.Status.ACTIVE,
            created_by=User.objects.get(email="owner@example.com"),
        )
        ProductVariant.objects.create(
            organization=self.organization, product=unpriced_product, sku="NO-PRICE"
        )
        Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Draft item",
            slug="draft-item",
            status=Product.Status.DRAFT,
            created_by=User.objects.get(email="owner@example.com"),
        )

        response = self.client.get(f"/api/v1/storefront/stores/{self.store.id}/products/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)
        coffee = next(item for item in response.json()["results"] if item["slug"] == "coffee")
        self.assertEqual(coffee["variants"][0]["price"], "12.50")
        unpriced = next(
            item for item in response.json()["results"] if item["slug"] == "unpriced-item"
        )
        self.assertEqual(unpriced["variants"], [])

    def test_public_product_detail_is_limited_to_the_selected_store(self):
        response = self.client.get(f"/api/v1/storefront/stores/{self.store.id}/products/coffee/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["variants"][0]["currency"], "USD")

        response = self.client.get(
            f"/api/v1/storefront/stores/{self.other_store.id}/products/coffee/"
        )
        self.assertEqual(response.status_code, 404)

    def test_public_catalog_rejects_invalid_pagination(self):
        response = self.client.get(
            f"/api/v1/storefront/stores/{self.store.id}/products/?page_size=1000"
        )
        self.assertEqual(response.status_code, 400)

    # --- Availability -----------------------------------------------------

    def add_item(self, variant, quantity=1):
        return self.client.post(
            f"/api/v1/storefront/stores/{self.store.id}/cart/items/",
            {"variant_id": str(variant.id), "quantity": quantity},
            content_type="application/json",
            **self.csrf_headers(),
        )

    def catalog_variant(self, slug="coffee"):
        response = self.client.get(f"/api/v1/storefront/stores/{self.store.id}/products/{slug}/")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_catalog_exposes_availability_but_not_stock_levels(self):
        product = self.catalog_variant()
        self.assertTrue(product["available"])
        self.assertTrue(product["variants"][0]["available"])
        self.assertNotIn("quantity", str(product))

        self.stock.reserved_quantity = 50
        self.stock.save()
        product = self.catalog_variant()
        self.assertFalse(product["available"])
        self.assertFalse(product["variants"][0]["available"])

    def test_digital_products_are_available_without_stock(self):
        digital = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="E-book",
            slug="e-book",
            product_type=Product.Type.DIGITAL,
            status=Product.Status.ACTIVE,
            created_by=User.objects.get(email="owner@example.com"),
        )
        variant = ProductVariant.objects.create(
            organization=self.organization, product=digital, sku="EBOOK-01"
        )
        Price.objects.create(
            organization=self.organization, variant=variant, amount=Decimal("5"), currency="USD"
        )

        self.assertTrue(self.catalog_variant("e-book")["variants"][0]["available"])
        self.assertEqual(self.add_item(variant).status_code, 201)

    def test_out_of_stock_physical_variant_cannot_be_added(self):
        self.stock.quantity = 0
        self.stock.save()

        response = self.add_item(self.variant)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(CartItem.objects.count(), 0)

    def test_stock_in_another_organization_does_not_count(self):
        self.stock.delete()
        foreign_warehouse = Warehouse.objects.create(
            organization=self.other_organization, name="Other", slug="other"
        )
        StockItem.objects.create(
            organization=self.other_organization,
            warehouse=foreign_warehouse,
            variant=self.variant,
            quantity=10,
        )

        self.assertFalse(self.catalog_variant()["available"])

    def test_cart_line_reports_items_that_became_unavailable(self):
        self.assertEqual(self.add_item(self.variant).status_code, 201)
        self.assertTrue(self.client.get(self.url).json()["items"][0]["available"])

        self.stock.reserved_quantity = 50
        self.stock.save()
        self.assertFalse(self.client.get(self.url).json()["items"][0]["available"])

        self.stock.reserved_quantity = 0
        self.stock.save()
        self.product.status = Product.Status.ARCHIVED
        self.product.save()
        self.assertFalse(self.client.get(self.url).json()["items"][0]["available"])

    # --- Public images ----------------------------------------------------

    def create_image(self, product=None, organization=None):
        product = product or self.product
        return ProductImage.objects.create(
            organization=organization or self.organization,
            product=product,
            storage_key=f"test/{product.id}/{ProductImage.objects.count()}.png",
            original_filename="internal-name.png",
            content_type="image/png",
            size_bytes=4,
            width=10,
            height=10,
            alt_text="Bag of coffee",
            created_by=User.objects.get(email="owner@example.com"),
        )

    def image_url(self, image, store=None):
        return f"/api/v1/storefront/stores/{(store or self.store).id}/images/{image.id}/"

    def test_catalog_and_cart_list_public_image_urls(self):
        image = self.create_image()

        product = self.catalog_variant()
        self.assertEqual(product["images"][0]["url"], self.image_url(image))
        self.assertEqual(product["images"][0]["alt_text"], "Bag of coffee")
        self.add_item(self.variant)
        self.assertEqual(
            self.client.get(self.url).json()["items"][0]["image_url"], self.image_url(image)
        )

    @patch("backend.apps.catalog.media.get_private_object")
    def test_public_image_is_streamed_with_cache_headers(self, get_object):
        get_object.return_value = {"Body": FakeBody(b"\x89PNG")}
        image = self.create_image()

        response = self.client.get(self.image_url(image))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"\x89PNG")
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["Cache-Control"], "public, max-age=300")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("internal-name", response["Content-Disposition"])
        get_object.assert_called_once_with(image.storage_key)

        response = self.client.get(self.image_url(image), HTTP_IF_NONE_MATCH=response["ETag"])
        self.assertEqual(response.status_code, 304)
        self.assertEqual(get_object.call_count, 1)

    @patch("backend.apps.catalog.media.get_private_object")
    def test_public_image_is_hidden_for_inactive_products_and_other_stores(self, get_object):
        get_object.return_value = {"Body": FakeBody(b"x")}
        image = self.create_image()

        self.assertEqual(self.client.get(self.image_url(image, self.other_store)).status_code, 404)
        self.product.status = Product.Status.DRAFT
        self.product.save()
        self.assertEqual(self.client.get(self.image_url(image)).status_code, 404)
        get_object.assert_not_called()

    @patch("backend.apps.catalog.media.get_private_object")
    def test_public_image_reports_storage_failure(self, get_object):
        get_object.side_effect = OSError("storage down")

        response = self.client.get(self.image_url(self.create_image()))

        self.assertEqual(response.status_code, 503)


class FakeBody:
    def __init__(self, data):
        self.data = data
        self.closed = False

    def iter_chunks(self, chunk_size):
        yield self.data

    def close(self):
        self.closed = True
