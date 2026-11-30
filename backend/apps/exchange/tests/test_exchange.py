"""CSV import and export: products, stock, orders, and the transfer history (plan U3.13)."""

import csv
import io
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import (
    Attribute,
    AttributeValue,
    Category,
    Price,
    Product,
    ProductVariant,
)
from backend.apps.exchange.models import Transfer
from backend.apps.orders.models import Customer, Order, OrderItem
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.limits import (
    LimitExceeded,
    register_limit_checker,
    unregister_limit_checker,
)


def upload(text, name="file.csv", encoding="utf-8"):
    return SimpleUploadedFile(name, text.encode(encoding), content_type="text/csv")


def rows_of(response):
    body = b"".join(response.streaming_content).decode("utf-8")
    assert body.startswith("﻿")
    delimiter = ";" if body.splitlines()[0].count(";") else ","
    return list(csv.DictReader(io.StringIO(body[1:]), delimiter=delimiter))


class ExchangeTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com", password="x")
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        Membership.objects.create(
            organization=self.org, user=self.owner, role=Membership.Role.OWNER, status="active"
        )
        self.store = Store.objects.create(
            organization=self.org, name="Shirts", slug="shirts", status=Store.Status.ACTIVE
        )
        self.panel = self.client_for(self.owner)
        size = Attribute.objects.create(
            organization=self.org, store=self.store, code="size", name="Size", level="variant"
        )
        for position, value in enumerate(("S", "M", "L")):
            AttributeValue.objects.create(attribute=size, value=value, position=position)
        brand = Attribute.objects.create(
            organization=self.org, store=self.store, code="brand", name="Brand", level="product"
        )
        AttributeValue.objects.create(attribute=brand, value="Acme", position=0)
        Category.objects.create(organization=self.org, store=self.store, name="Tees", slug="tees")

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def member(self, role):
        user = User.objects.create_user(email=f"{role}@example.com", password="x")
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return self.client_for(user)

    def import_products(self, text, *, dry_run=False, client=None, **extra):
        return (client or self.panel).post(
            "/api/v1/exchange/products/import/",
            {"store_id": str(self.store.id), "file": upload(text, **extra), "dry_run": dry_run},
            format="multipart",
        )


PRODUCTS = (
    "sku,product_slug,product_name,product_status,description,categories,price.PLN,attr.size,attr.brand,attr.fit\n"
    "TEE-S,tee,Tee,active,Soft cotton,tees,49.00,s,Acme,slim\n"
    'TEE-M,tee,Tee,active,Soft cotton,tees,"49,50",M,Acme,\n'
)


class ProductImportTests(ExchangeTestCase):
    def test_a_check_reports_without_saving(self):
        response = self.import_products(PRODUCTS, dry_run=True)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["applied"])
        self.assertEqual(response.data["errors"], [])
        self.assertEqual(response.data["totals"], {"products_created": 1, "variants_created": 2})
        self.assertFalse(Product.objects.exists())
        self.assertFalse(Transfer.objects.exists())

    def test_import_creates_products_variants_prices_and_attributes(self):
        response = self.import_products(PRODUCTS)

        self.assertTrue(response.data["applied"], response.data)
        product = Product.objects.get(store=self.store, slug="tee")
        self.assertEqual(product.status, "active")
        self.assertEqual(product.attributes, {"brand": "Acme"})
        self.assertEqual([c.slug for c in product.categories.all()], ["tees"])
        small = ProductVariant.objects.get(sku="TEE-S")
        # The defined value takes the definition's spelling; undefined keys stay free text.
        self.assertEqual(small.attributes, {"size": "S", "fit": "slim"})
        self.assertEqual(
            Price.objects.get(variant__sku="TEE-M", currency="PLN").amount, Decimal("49.50")
        )
        transfer = Transfer.objects.get()
        self.assertEqual(
            (transfer.kind, transfer.direction, transfer.rows), ("products", "import", 2)
        )
        self.assertEqual(transfer.user, self.owner)

    def test_update_by_sku_changes_only_the_columns_in_the_file(self):
        self.import_products(PRODUCTS)

        response = self.import_products("sku,price.PLN,description\nTEE-S,59.00,\n")

        self.assertEqual(response.data["totals"], {"products_updated": 1, "variants_updated": 1})
        product = Product.objects.get(slug="tee")
        self.assertEqual(product.description, "")  # an empty cell clears
        self.assertEqual(product.name, "Tee")  # no column, no change
        self.assertEqual(Price.objects.get(variant__sku="TEE-S").amount, Decimal("59.00"))
        self.assertEqual(Price.objects.get(variant__sku="TEE-M").amount, Decimal("49.50"))

    def test_one_bad_row_saves_nothing(self):
        text = PRODUCTS + "TEE-L,tee,Tee,active,Soft cotton,tees,abc,XL,Acme,\n"

        response = self.import_products(text)

        self.assertFalse(response.data["applied"])
        self.assertEqual(
            [(e["row"], e["column"]) for e in response.data["errors"]],
            [(4, "price.PLN"), (4, "attr.size")],
        )
        self.assertFalse(Product.objects.exists())

    def test_rows_of_one_product_must_agree(self):
        text = "sku,product_slug,product_name\nA-1,shirt,Shirt\nA-2,shirt,Other name\n"

        response = self.import_products(text)

        self.assertEqual(response.data["errors"][0]["row"], 3)
        self.assertIn("Differs from row 2", response.data["errors"][0]["message"])

    def test_a_sku_of_another_store_is_refused(self):
        other = Store.objects.create(organization=self.org, name="Mugs", slug="mugs")
        product = Product.objects.create(
            organization=self.org, store=other, name="Mug", slug="mug", created_by=self.owner
        )
        ProductVariant.objects.create(organization=self.org, product=product, sku="MUG-1")

        response = self.import_products("sku,product_name\nmug-1,Mug\n")

        self.assertEqual(response.data["errors"][0]["column"], "sku")
        self.assertEqual(Product.objects.filter(store=self.store).count(), 0)

    def test_unknown_columns_and_unreadable_files_are_refused(self):
        self.assertEqual(
            self.import_products("sku,colour\nA,red\n").data["errors"][0],
            {"row": 1, "column": "colour", "message": "Unknown column."},
        )
        response = self.import_products("sku,sku\nA,B\n")
        self.assertEqual(response.status_code, 400)
        self.assertIn("more than once", response.data["detail"])

    def test_plan_limit_stops_the_import_and_saves_nothing(self):
        def one_product_only(organization, resource):
            if resource == "products" and organization.products.count() >= 1:
                raise LimitExceeded(resource, limit=1)

        register_limit_checker(one_product_only)
        self.addCleanup(unregister_limit_checker, one_product_only)
        text = "sku,product_name\nA-1,First\nB-1,Second\n"

        response = self.import_products(text)

        self.assertFalse(response.data["applied"])
        self.assertEqual(response.data["errors"][0]["row"], 3)
        self.assertFalse(Product.objects.exists())

    def test_semicolons_windows_1250_and_excel_apostrophes(self):
        text = 'sku;product_name;price.PLN\nZ-1;\'=Żółw;"12,30"\n'

        response = self.import_products(text, encoding="cp1250")

        self.assertTrue(response.data["applied"], response.data)
        self.assertEqual(Product.objects.get().name, "=Żółw")
        self.assertEqual(Price.objects.get().amount, Decimal("12.30"))

    def test_only_catalog_managers_can_import(self):
        response = self.import_products(PRODUCTS, client=self.member("sales"))

        self.assertEqual(response.status_code, 403)


class ProductExportTests(ExchangeTestCase):
    def test_export_then_import_changes_nothing(self):
        self.import_products(PRODUCTS)
        Product.objects.filter(slug="tee").update(name="=SUM(A1)")

        response = self.panel.get(
            "/api/v1/exchange/products/export/",
            {"store_id": str(self.store.id), "delimiter": "semicolon"},
        )

        self.assertEqual(response.status_code, 200)
        rows = {row["sku"]: row for row in rows_of(response)}
        self.assertEqual(rows["TEE-S"]["product_name"], "'=SUM(A1)")  # not run as a formula
        self.assertEqual(rows["TEE-M"]["price.PLN"], "49,50")
        self.assertEqual(rows["TEE-M"]["attr.brand"], "Acme")
        self.assertEqual(rows["TEE-S"]["attr.fit"], "slim")
        body = b"".join(
            self.panel.get(
                "/api/v1/exchange/products/export/",
                {"store_id": str(self.store.id), "delimiter": "semicolon"},
            ).streaming_content
        )
        again = self.panel.post(
            "/api/v1/exchange/products/import/",
            {
                "store_id": str(self.store.id),
                "file": SimpleUploadedFile("p.csv", body, content_type="text/csv"),
                "dry_run": True,
            },
            format="multipart",
        )
        self.assertEqual(again.data["errors"], [])
        self.assertEqual(again.data["totals"], {"rows_unchanged": 2})
        self.assertEqual(Transfer.objects.filter(direction="export").count(), 2)

    def test_another_organizations_store_is_not_found(self):
        other = Organization.objects.create(name="Other", slug="other", status="active")
        store = Store.objects.create(organization=other, name="X", slug="x")

        response = self.panel.get("/api/v1/exchange/products/export/", {"store_id": str(store.id)})

        self.assertEqual(response.status_code, 404)


class StockTests(ExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.import_products(PRODUCTS)
        self.warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.small = ProductVariant.objects.get(sku="TEE-S")
        StockItem.objects.create(
            organization=self.org,
            warehouse=self.warehouse,
            variant=self.small,
            quantity=10,
            reserved_quantity=4,
        )

    def import_stock(self, text, dry_run=False):
        return self.panel.post(
            "/api/v1/exchange/stock/import/",
            {"file": upload(text), "dry_run": dry_run, "reason": "count"},
            format="multipart",
        )

    def test_import_sets_quantities_with_movements(self):
        response = self.import_stock("sku,warehouse,quantity\ntee-s,Main,7\nTEE-M,main,5\n")

        self.assertTrue(response.data["applied"], response.data)
        self.assertEqual(StockItem.objects.get(variant=self.small).quantity, 7)
        movements = {m.stock_item.variant.sku: m for m in StockMovement.objects.all()}
        self.assertEqual(movements["TEE-S"].delta, -3)
        self.assertEqual(movements["TEE-M"].delta, 5)
        self.assertEqual(movements["TEE-M"].reason, "CSV import: count")
        self.assertEqual(movements["TEE-M"].created_by, self.owner)

    def test_a_quantity_below_reserved_saves_nothing(self):
        response = self.import_stock("sku,warehouse,quantity\nTEE-M,Main,5\nTEE-S,Main,3\n")

        self.assertFalse(response.data["applied"])
        self.assertEqual(response.data["errors"][0]["row"], 3)
        self.assertFalse(StockMovement.objects.exists())
        self.assertFalse(StockItem.objects.filter(variant__sku="TEE-M").exists())

    def test_a_check_changes_nothing(self):
        response = self.import_stock("sku,warehouse,quantity\nTEE-S,Main,8\n", dry_run=True)

        self.assertEqual(response.data["totals"], {"items_changed": 1})
        self.assertEqual(StockItem.objects.get(variant=self.small).quantity, 10)

    def test_export_lists_quantities(self):
        response = self.panel.get("/api/v1/exchange/stock/export/")

        self.assertEqual(
            rows_of(response),
            [
                {
                    "sku": "TEE-S",
                    "product": "Tee",
                    "warehouse": "Main",
                    "quantity": "10",
                    "reserved": "4",
                }
            ],
        )


class OrderExportTests(ExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.import_products(PRODUCTS)
        customer = Customer.objects.create(
            organization=self.org, email="ann@example.com", first_name="=cmd", last_name="Nowak"
        )
        self.order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            status="confirmed",
            shipping_total=Decimal("10.00"),
            shipping_address={"city": "Kraków", "postal_code": "30-001"},
        )
        OrderItem.objects.create(
            order=self.order,
            variant=ProductVariant.objects.get(sku="TEE-S"),
            product_name="Tee",
            sku="TEE-S",
            quantity=2,
            unit_price=Decimal("49.00"),
        )

    def test_export_holds_buyers_data_and_is_recorded(self):
        response = self.panel.get("/api/v1/exchange/orders/export/", {"status": "confirmed"})

        rows = rows_of(response)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["number"], self.order.number)
        self.assertEqual(row["email"], "ann@example.com")
        self.assertEqual(row["first_name"], "'=cmd")
        self.assertEqual(row["shipping_city"], "Kraków")
        self.assertEqual(row["grand_total"], "108.00")
        self.assertEqual(row["items"], "TEE-S x 2")
        transfer = Transfer.objects.get(kind="orders")
        self.assertEqual((transfer.rows, transfer.details), (1, {"status": "confirmed"}))

    def test_filters_by_dates(self):
        response = self.panel.get(
            "/api/v1/exchange/orders/export/",
            {"created_from": "2000-01-01", "created_to": "2000-01-02"},
        )

        self.assertEqual(rows_of(response), [])

    def test_only_members_who_manage_orders_can_export(self):
        self.assertEqual(
            self.member("warehouse").get("/api/v1/exchange/orders/export/").status_code, 403
        )
        self.assertEqual(
            self.member("sales").get("/api/v1/exchange/orders/export/").status_code, 200
        )


class HistoryTests(ExchangeTestCase):
    def test_owners_see_who_exported_what(self):
        self.panel.get("/api/v1/exchange/orders/export/")

        history = self.panel.get("/api/v1/exchange/history/").json()

        self.assertEqual(
            [(h["kind"], h["direction"], h["user"]) for h in history],
            [("orders", "export", "owner@example.com")],
        )

    def test_other_roles_cannot_read_the_history(self):
        self.assertEqual(self.member("manager").get("/api/v1/exchange/history/").status_code, 403)
