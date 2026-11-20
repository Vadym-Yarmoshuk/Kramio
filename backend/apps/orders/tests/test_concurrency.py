import threading
from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test import Client, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.carts.models import CartItem
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Price, Product, ProductVariant
from backend.apps.orders.models import Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


def run_concurrently(*calls):
    """Start every call at the same moment in its own thread and DB connection."""
    barrier = threading.Barrier(len(calls))
    results = [None] * len(calls)
    errors = []

    def worker(index, call):
        try:
            barrier.wait(timeout=10)
            results[index] = call()
        except Exception as exc:  # noqa: BLE001 - re-raised in the main thread
            errors.append(exc)
        finally:
            connection.close()

    threads = [
        threading.Thread(target=worker, args=(index, call)) for index, call in enumerate(calls)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    if errors:
        raise errors[0]
    return results


@skipUnless(connection.vendor == "postgresql", "Row locking needs PostgreSQL.")
# Real commits run on_commit hooks; do not send dispatch requests to the dev broker.
@override_settings(OUTBOX_DISPATCH_ON_COMMIT=False)
class ConcurrentStockReservationTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="owner@example.com", password="test-pass")
        self.organization = Organization.objects.create(
            name="Acme", slug="acme", status=Organization.Status.ACTIVE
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
        product = Product.objects.create(
            organization=self.organization,
            store=self.store,
            name="Coffee",
            slug="coffee",
            status=Product.Status.ACTIVE,
            created_by=self.user,
        )
        self.variant = ProductVariant.objects.create(
            organization=self.organization, product=product, sku="COFFEE-01"
        )
        Price.objects.create(
            organization=self.organization,
            variant=self.variant,
            amount=Decimal("12.50"),
            currency="USD",
        )
        warehouse = Warehouse.objects.create(
            organization=self.organization, name="Main", slug="main"
        )
        self.stock = StockItem.objects.create(
            organization=self.organization, warehouse=warehouse, variant=self.variant, quantity=5
        )

    def client_for_owner(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        session = client.session
        session["active_organization_id"] = str(self.organization.id)
        session.save()
        return client

    def create_order(self, quantity):
        response = self.client_for_owner().post(
            "/api/v1/orders/",
            {
                "store_id": str(self.store.id),
                "customer": {"email": "buyer@example.com"},
                "items": [{"variant_id": str(self.variant.id), "quantity": quantity}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def test_two_confirmations_cannot_reserve_the_same_stock(self):
        first, second = self.create_order(3), self.create_order(3)
        clients = [self.client_for_owner(), self.client_for_owner()]

        responses = run_concurrently(
            *(
                lambda client=client, order_id=order_id: client.patch(
                    f"/api/v1/orders/{order_id}/", {"status": "confirmed"}, format="json"
                )
                for client, order_id in zip(clients, (first, second), strict=True)
            )
        )

        self.assertEqual(sorted(response.status_code for response in responses), [200, 409])
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 3)
        self.assertEqual(Order.objects.filter(status=Order.Status.CONFIRMED).count(), 1)

    def test_parallel_confirmations_succeed_when_stock_is_sufficient(self):
        orders = [self.create_order(1) for _ in range(4)]
        clients = [self.client_for_owner() for _ in orders]

        responses = run_concurrently(
            *(
                lambda client=client, order_id=order_id: client.patch(
                    f"/api/v1/orders/{order_id}/", {"status": "confirmed"}, format="json"
                )
                for client, order_id in zip(clients, orders, strict=True)
            )
        )

        self.assertEqual([response.status_code for response in responses], [200] * 4)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.reserved_quantity, 4)

    def test_parallel_cart_additions_are_not_lost(self):
        cart_url = f"/api/v1/storefront/stores/{self.store.id}/cart/"
        owner = Client()
        owner.get(cart_url)
        owner.post(
            f"{cart_url}items/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            content_type="application/json",
        )
        cookie_name = f"commerce_cart_{self.store.id.hex}"
        token = owner.cookies[cookie_name].value
        clients = []
        for _ in range(5):
            client = Client()
            client.cookies[cookie_name] = token
            clients.append(client)

        responses = run_concurrently(
            *(
                lambda client=client: client.post(
                    f"{cart_url}items/",
                    {"variant_id": str(self.variant.id), "quantity": 2},
                    content_type="application/json",
                )
                for client in clients
            )
        )

        self.assertEqual([response.status_code for response in responses], [200] * 5)
        self.assertEqual(CartItem.objects.get().quantity, 11)
