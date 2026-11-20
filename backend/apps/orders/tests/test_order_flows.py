from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.orders.models import (
    Customer,
    CustomerAddress,
    Order,
    OrderItem,
    OrderStatusHistory,
)
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class OrderFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com", password="test-pass")
        self.organization = Organization.objects.create(
            name="Acme",
            slug="acme",
            status=Organization.Status.ACTIVE,
        )
        Membership.objects.create(
            organization=self.organization,
            user=self.user,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.store = Store.objects.create(
            organization=self.organization,
            name="Main Store",
            slug="main-store",
            default_currency="USD",
            status=Store.Status.ACTIVE,
        )
        self.product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Coffee",
            slug="coffee",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.organization,
            product=self.product,
            sku="COFFEE-01",
        )
        self.price = Price.objects.create(
            organization=self.organization,
            variant=self.variant,
            amount=Decimal("12.50"),
            currency="USD",
        )
        self.warehouse = Warehouse.objects.create(
            organization=self.organization,
            name="Main Warehouse",
            slug="main-warehouse",
        )
        self.stock = StockItem.objects.create(
            organization=self.organization,
            warehouse=self.warehouse,
            variant=self.variant,
            quantity=10,
        )
        self.client = APIClient()
        self.authenticate(self.user, self.organization)

    def authenticate(self, user, organization):
        self.client.force_authenticate(user=user)
        session = self.client.session
        session["active_organization_id"] = str(organization.id)
        session.save()

    def create_order(self, *, email="buyer@example.com", items=None, extra=None):
        payload = {
            "store_id": str(self.store.id),
            "customer": {"email": email, "first_name": "Buyer", "last_name": "One"},
            "items": items or [{"variant_id": str(self.variant.id), "quantity": 2}],
        }
        payload.update(extra or {})
        response = self.client.post("/api/v1/orders/", payload, format="json")
        return response

    def update_order_status(self, order_id, new_status):
        return self.client.patch(
            f"/api/v1/orders/{order_id}/",
            {"status": new_status},
            format="json",
        )

    def test_order_uses_server_price_snapshot_and_selected_address(self):
        customer = Customer.objects.create(
            organization=self.organization,
            email="buyer@example.com",
            first_name="Buyer",
            last_name="One",
        )
        address = CustomerAddress.objects.create(
            customer=customer,
            address_type=CustomerAddress.Type.SHIPPING,
            first_name="Buyer",
            last_name="One",
            line1="1 Test Street",
            city="Warsaw",
            postal_code="00-001",
            country_code="PL",
        )

        response = self.create_order(
            extra={"shipping_address_id": str(address.id)},
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["total"], Decimal("25.00"))
        self.assertEqual(response.data["shipping_address"]["line1"], "1 Test Street")
        order_item = OrderItem.objects.get(order_id=response.data["id"])
        self.price.amount = Decimal("99.00")
        self.price.save(update_fields=("amount", "updated_at"))
        self.assertEqual(order_item.unit_price, Decimal("12.50"))

    def test_rejects_an_address_that_does_not_belong_to_order_customer(self):
        other_customer = Customer.objects.create(
            organization=self.organization,
            email="other@example.com",
        )
        address = CustomerAddress.objects.create(
            customer=other_customer,
            address_type=CustomerAddress.Type.SHIPPING,
            first_name="Other",
            line1="2 Other Street",
            city="Krakow",
            postal_code="30-001",
            country_code="PL",
        )

        response = self.create_order(extra={"shipping_address_id": str(address.id)})

        self.assertEqual(response.status_code, 400)
        self.assertIn("does not belong", response.data["detail"])
        self.assertFalse(Order.objects.exists())

    def test_confirmation_reserves_cancellation_releases_and_shipping_deducts_stock(self):
        response = self.create_order(
            items=[
                {"variant_id": str(self.variant.id), "quantity": 1},
                {"variant_id": str(self.variant.id), "quantity": 1},
            ],
        )
        self.assertEqual(response.status_code, 201, response.data)
        order_id = response.data["id"]

        confirmed = self.update_order_status(order_id, Order.Status.CONFIRMED)
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 2)
        self.assertEqual(confirmed.data["warehouse_name"], self.warehouse.name)

        invalid = self.update_order_status(order_id, Order.Status.SHIPPED)
        self.assertEqual(invalid.status_code, 409)

        processing = self.update_order_status(order_id, Order.Status.PROCESSING)
        self.assertEqual(processing.status_code, 200, processing.data)
        shipped = self.update_order_status(order_id, Order.Status.SHIPPED)
        self.assertEqual(shipped.status_code, 200, shipped.data)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 8)
        self.assertEqual(self.stock.reserved_quantity, 0)
        self.assertEqual(StockMovement.objects.filter(delta=-2).count(), 1)
        self.assertEqual(OrderStatusHistory.objects.filter(order_id=order_id).count(), 3)

    def test_cancellation_releases_reservation_and_insufficient_stock_is_rejected(self):
        response = self.create_order()
        order_id = response.data["id"]
        self.assertEqual(
            self.update_order_status(order_id, Order.Status.CONFIRMED).status_code, 200
        )
        cancelled = self.update_order_status(order_id, Order.Status.CANCELLED)
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 0)

        self.stock.quantity = 1
        self.stock.save(update_fields=("quantity",))
        second_order = self.create_order(email="second@example.com")
        failed_confirmation = self.update_order_status(
            second_order.data["id"], Order.Status.CONFIRMED
        )
        self.assertEqual(failed_confirmation.status_code, 409)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 0)
        self.assertEqual(Order.objects.get(pk=second_order.data["id"]).status, Order.Status.DRAFT)

    def test_digital_order_does_not_require_or_reserve_warehouse_stock(self):
        self.variant.status = ProductVariant.Status.ARCHIVED
        self.variant.save(update_fields=("status", "updated_at"))
        digital_product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Guide",
            slug="guide",
            product_type=Product.Type.DIGITAL,
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        digital_variant = ProductVariant.objects.create(
            organization=self.organization,
            product=digital_product,
            sku="GUIDE-01",
        )
        Price.objects.create(
            organization=self.organization,
            variant=digital_variant,
            amount=Decimal("5.00"),
            currency="USD",
        )

        order_response = self.create_order(
            items=[{"variant_id": str(digital_variant.id), "quantity": 1}],
        )
        self.assertEqual(order_response.status_code, 201, order_response.data)
        order_id = order_response.data["id"]
        self.assertEqual(
            self.update_order_status(order_id, Order.Status.CONFIRMED).status_code, 200
        )
        self.assertEqual(
            self.update_order_status(order_id, Order.Status.PROCESSING).status_code, 200
        )
        shipped = self.update_order_status(order_id, Order.Status.SHIPPED)
        self.assertEqual(shipped.status_code, 200, shipped.data)
        self.assertIsNone(Order.objects.get(pk=order_id).warehouse_id)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 10)
        self.assertEqual(self.stock.reserved_quantity, 0)

    def test_order_and_customer_lists_are_scoped_to_selected_organization(self):
        created = self.create_order()
        self.assertEqual(created.status_code, 201, created.data)
        customer_id = created.data["customer"]["id"]
        customer = Customer.objects.get(pk=customer_id)
        address = CustomerAddress.objects.create(
            customer=customer,
            address_type=CustomerAddress.Type.SHIPPING,
            first_name="Buyer",
            line1="1 Tenant Street",
            city="Warsaw",
            postal_code="00-001",
            country_code="PL",
        )

        other_user = User.objects.create_user(email="other-owner@example.com", password="test-pass")
        other_organization = Organization.objects.create(
            name="Other Org",
            slug="other-org",
            status=Organization.Status.ACTIVE,
        )
        Membership.objects.create(
            organization=other_organization,
            user=other_user,
            role=Membership.Role.OWNER,
            status=Membership.Status.ACTIVE,
        )
        self.authenticate(other_user, other_organization)

        orders_response = self.client.get("/api/v1/orders/")
        customers_response = self.client.get("/api/v1/orders/customers/")
        addresses_response = self.client.get(
            f"/api/v1/orders/customers/{customer_id}/addresses/{address.id}/"
        )
        order_detail_response = self.update_order_status(created.data["id"], Order.Status.CONFIRMED)

        self.assertEqual(orders_response.status_code, 200)
        self.assertEqual(orders_response.data["count"], 0)
        self.assertEqual(orders_response.data["results"], [])
        self.assertEqual(customers_response.status_code, 200)
        self.assertEqual(customers_response.data, [])
        self.assertEqual(addresses_response.status_code, 404)
        self.assertEqual(order_detail_response.status_code, 404)

    def test_viewer_cannot_create_orders_and_suspended_membership_cannot_read_tenant_data(self):
        viewer = User.objects.create_user(email="viewer@example.com", password="test-pass")
        membership = Membership.objects.create(
            organization=self.organization,
            user=viewer,
            role=Membership.Role.VIEWER,
            status=Membership.Status.ACTIVE,
        )
        self.authenticate(viewer, self.organization)

        denied = self.create_order(email="viewer-order@example.com")
        self.assertEqual(denied.status_code, 403)
        self.assertFalse(Order.objects.exists())

        membership.status = Membership.Status.SUSPENDED
        membership.save(update_fields=("status", "updated_at"))
        denied_read = self.client.get("/api/v1/orders/")
        self.assertEqual(denied_read.status_code, 400)
        self.assertIn("Select an active organization", denied_read.data["detail"])

    def test_order_cannot_use_another_organizations_store_or_variant(self):
        other_organization = Organization.objects.create(
            name="Second Tenant",
            slug="second-tenant",
            status=Organization.Status.ACTIVE,
        )
        other_store = Store.objects.create(
            organization=other_organization,
            name="Second Store",
            slug="second-store",
            status=Store.Status.ACTIVE,
        )
        other_product = Product.objects.create(
            organization=other_organization,
            store=other_store,
            name="Private Product",
            slug="private-product",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        other_variant = ProductVariant.objects.create(
            organization=other_organization,
            product=other_product,
            sku="PRIVATE-01",
        )
        Price.objects.create(
            organization=other_organization,
            variant=other_variant,
            amount=Decimal("7.00"),
            currency="USD",
        )

        foreign_store_response = self.create_order(extra={"store_id": str(other_store.id)})
        foreign_variant_response = self.create_order(
            items=[{"variant_id": str(other_variant.id), "quantity": 1}],
        )

        self.assertEqual(foreign_store_response.status_code, 400)
        self.assertEqual(foreign_variant_response.status_code, 400)
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Customer.objects.exists())
