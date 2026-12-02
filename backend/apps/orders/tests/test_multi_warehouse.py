"""Fulfilment from several warehouses and expiry of panel reservations (plan U3.6)."""

import uuid
from datetime import timedelta

from django.db import transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.activity.models import ActivityEntry
from backend.apps.catalog.availability import variants_in_stock
from backend.apps.catalog.inventory_models import StockItem, StockMovement, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.events.models import OutboxEvent
from backend.apps.notifications import handlers
from backend.apps.notifications.models import Notification
from backend.apps.orders.models import Customer, Order, OrderAllocation, OrderItem
from backend.apps.orders.services import OrderRuleError, change_status, expire_panel_orders
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store


class WarehouseTestCase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )
        self.customer = Customer.objects.create(organization=self.org, email="anna@example.com")
        self.mug = self.variant("MUG-1")
        self.cup = self.variant("CUP-1")
        # Names sort the other way round, so the tests prove that priority decides.
        self.main = self.warehouse("Zeta main", priority=10)
        self.second = self.warehouse("Alpha second", priority=20)
        self.returns = self.warehouse("Returns", priority=1, sellable=False)

    def member(self, email, role):
        user = User.objects.create_user(email=email)
        Membership.objects.create(organization=self.org, user=user, role=role, status="active")
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_login(user)
        session = client.session
        session["active_organization_id"] = str(self.org.id)
        session.save()
        return client

    def variant(self, sku):
        product = Product.objects.create(
            organization=self.org,
            store=self.store,
            name=sku.title(),
            slug=sku.lower(),
            status=Product.Status.ACTIVE,
            created_by=self.owner,
        )
        return ProductVariant.objects.create(organization=self.org, product=product, sku=sku)

    def warehouse(self, name, *, priority, sellable=True):
        return Warehouse.objects.create(
            organization=self.org,
            name=name,
            slug=name.lower().replace(" ", "-"),
            priority=priority,
            sellable=sellable,
        )

    def stock(self, warehouse, variant, quantity):
        return StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=variant, quantity=quantity
        )

    def order(self, *lines, source=Order.Source.PANEL):
        order = Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=self.customer,
            currency="PLN",
            source=source,
        )
        for variant, quantity in lines:
            OrderItem.objects.create(
                order=order,
                variant=variant,
                product_name=variant.product.name,
                sku=variant.sku,
                quantity=quantity,
                unit_price="10.00",
            )
        return order

    def move(self, order, status):
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            change_status(locked, status, actor=self.owner)
        order.refresh_from_db()
        return order

    def allocations(self, order):
        return sorted(
            (a.warehouse.name, a.variant.sku, a.quantity)
            for a in OrderAllocation.objects.filter(order=order).select_related(
                "warehouse", "variant"
            )
        )

    def reserved(self, warehouse, variant):
        return StockItem.objects.get(warehouse=warehouse, variant=variant).reserved_quantity


class AllocationTests(WarehouseTestCase):
    def test_one_warehouse_takes_the_whole_order_by_priority(self):
        for warehouse in (self.main, self.second):
            self.stock(warehouse, self.mug, 10)
            self.stock(warehouse, self.cup, 10)

        order = self.move(self.order((self.mug, 2), (self.cup, 1)), Order.Status.CONFIRMED)

        self.assertEqual(
            self.allocations(order), [("Zeta main", "CUP-1", 1), ("Zeta main", "MUG-1", 2)]
        )
        self.assertEqual(order.warehouse, self.main)
        self.assertEqual(self.reserved(self.main, self.mug), 2)

    def test_a_warehouse_with_everything_beats_a_split(self):
        self.stock(self.main, self.mug, 10)  # the first warehouse lacks cups
        self.stock(self.second, self.mug, 10)
        self.stock(self.second, self.cup, 10)

        order = self.move(self.order((self.mug, 2), (self.cup, 1)), Order.Status.CONFIRMED)

        self.assertEqual({row[0] for row in self.allocations(order)}, {"Alpha second"})
        self.assertEqual(order.warehouse, self.second)

    def test_lines_are_split_over_warehouses_by_priority(self):
        self.stock(self.main, self.mug, 3)
        self.stock(self.second, self.mug, 4)
        self.stock(self.second, self.cup, 1)

        order = self.move(self.order((self.mug, 5), (self.cup, 1)), Order.Status.CONFIRMED)

        self.assertEqual(
            self.allocations(order),
            [("Alpha second", "CUP-1", 1), ("Alpha second", "MUG-1", 2), ("Zeta main", "MUG-1", 3)],
        )
        self.assertIsNone(order.warehouse)
        self.assertEqual(self.reserved(self.main, self.mug), 3)
        self.assertEqual(self.reserved(self.second, self.mug), 2)

    def test_reserved_stock_is_not_available_again(self):
        self.stock(self.main, self.mug, 3)
        StockItem.objects.filter(warehouse=self.main).update(reserved_quantity=2)
        self.stock(self.second, self.mug, 5)

        order = self.move(self.order((self.mug, 3)), Order.Status.CONFIRMED)

        self.assertEqual(self.allocations(order), [("Alpha second", "MUG-1", 3)])

    def test_a_split_skips_a_warehouse_whose_stock_is_all_reserved(self):
        self.stock(self.main, self.mug, 2)
        StockItem.objects.filter(warehouse=self.main).update(reserved_quantity=2)
        self.stock(self.second, self.mug, 2)
        third = self.warehouse("Third", priority=30)
        self.stock(third, self.mug, 1)

        order = self.move(self.order((self.mug, 3)), Order.Status.CONFIRMED)

        self.assertEqual(
            self.allocations(order), [("Alpha second", "MUG-1", 2), ("Third", "MUG-1", 1)]
        )

    def test_a_warehouse_that_does_not_sell_is_never_used(self):
        self.stock(self.returns, self.mug, 100)
        self.stock(self.main, self.mug, 1)
        self.stock(self.second, self.mug, 1)

        with self.assertRaisesMessage(OrderRuleError, "MUG-1: 2 of 3"):
            self.move(self.order((self.mug, 3)), Order.Status.CONFIRMED)

        self.assertFalse(OrderAllocation.objects.exists())
        self.assertEqual(self.reserved(self.main, self.mug), 0)  # nothing reserved

    def test_shipping_deducts_and_cancelling_releases_every_allocation(self):
        self.stock(self.main, self.mug, 3)
        self.stock(self.second, self.mug, 4)
        shipped = self.move(self.order((self.mug, 5)), Order.Status.CONFIRMED)
        self.move(shipped, Order.Status.PROCESSING)
        self.move(shipped, Order.Status.SHIPPED)

        main = StockItem.objects.get(warehouse=self.main, variant=self.mug)
        second = StockItem.objects.get(warehouse=self.second, variant=self.mug)
        self.assertEqual((main.quantity, main.reserved_quantity), (0, 0))
        self.assertEqual((second.quantity, second.reserved_quantity), (2, 0))
        self.assertEqual(StockMovement.objects.filter(delta__lt=0).count(), 2)
        self.assertEqual(len(self.allocations(shipped)), 2)  # kept: where it was shipped from

        cancelled = self.move(self.order((self.mug, 2)), Order.Status.CONFIRMED)
        self.assertEqual(self.reserved(self.second, self.mug), 2)
        self.move(cancelled, Order.Status.CANCELLED)

        self.assertEqual(self.reserved(self.second, self.mug), 0)
        self.assertEqual(self.allocations(cancelled), [])

    def test_the_status_event_lists_the_allocations(self):
        self.stock(self.main, self.mug, 3)
        self.stock(self.second, self.mug, 4)

        order = self.move(self.order((self.mug, 5)), Order.Status.CONFIRMED)

        event = OutboxEvent.objects.filter(event_type="order.status_changed").latest("created_at")
        self.assertIsNone(event.payload["warehouse_id"])
        self.assertEqual(
            sorted((row["warehouse_id"], row["quantity"]) for row in event.payload["allocations"]),
            sorted([(str(self.main.id), 3), (str(self.second.id), 2)]),
        )
        self.assertEqual(order.status, Order.Status.CONFIRMED)

    def test_the_storefront_counts_only_sellable_warehouses(self):
        self.stock(self.returns, self.mug, 5)
        self.assertEqual(variants_in_stock(self.org.id, [self.mug.id]), set())

        self.stock(self.second, self.mug, 1)
        self.assertEqual(variants_in_stock(self.org.id, [self.mug.id]), {self.mug.id})


class ExpiryTests(WarehouseTestCase):
    def setUp(self):
        super().setUp()
        self.stock(self.main, self.mug, 50)

    def confirmed(self, days_ago, **kwargs):
        order = self.move(self.order((self.mug, 1), **kwargs), Order.Status.CONFIRMED)
        order.status_history.filter(to_status=Order.Status.CONFIRMED).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
        return order

    def test_a_panel_order_expires_after_the_organization_period(self):
        old = self.confirmed(15)
        recent = self.confirmed(13)

        self.assertEqual(expire_panel_orders(), 1)

        old.refresh_from_db()
        recent.refresh_from_db()
        self.assertEqual(old.status, Order.Status.CANCELLED)
        self.assertEqual(recent.status, Order.Status.CONFIRMED)
        self.assertEqual(self.reserved(self.main, self.mug), 1)  # only the recent one holds
        event = OutboxEvent.objects.get(event_type="order.expired")
        self.assertEqual(event.payload, {"source": "panel", "number": old.number})

    def test_what_never_expires(self):
        paid = self.confirmed(30)
        Order.objects.filter(pk=paid.pk).update(payment_status=Order.PaymentStatus.PAID)
        in_progress = self.confirmed(30)
        self.move(in_progress, Order.Status.PROCESSING)
        checkout = self.confirmed(30, source=Order.Source.CHECKOUT)

        self.assertEqual(expire_panel_orders(), 0)

        self.org.panel_order_expiry_days = 0
        self.org.save()
        self.confirmed(400)
        self.assertEqual(expire_panel_orders(), 0)
        checkout.refresh_from_db()
        self.assertEqual(checkout.status, Order.Status.CONFIRMED)

    def test_the_organization_period_counts(self):
        self.org.panel_order_expiry_days = 3
        self.org.save()
        self.confirmed(4)

        self.assertEqual(expire_panel_orders(), 1)

    def test_order_roles_get_a_notice_for_a_panel_order_only(self):
        seller = self.member("seller@example.com", Membership.Role.SALES)
        keeper = self.member("keeper@example.com", Membership.Role.WAREHOUSE)
        order = self.confirmed(20)
        expire_panel_orders()
        event = OutboxEvent.objects.get(event_type="order.expired")

        handlers.order_expired(event)
        handlers.order_expired(event)  # a repeated delivery adds nothing

        notices = Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED)
        self.assertEqual(sorted(n.user.email for n in notices), [self.owner.email, seller.email])
        self.assertEqual(notices.first().link, f"/orders/{order.id}")
        self.assertFalse(notices.filter(user=keeper).exists())

        checkout_event = OutboxEvent(
            id=uuid.uuid4(),
            event_type="order.expired",
            aggregate_type="order",
            aggregate_id=order.id,
            organization_id=self.org.id,
            payload={"source": "checkout"},
        )
        handlers.order_expired(checkout_event)
        fresh = Notification.objects.filter(kind=Notification.Kind.ORDER_EXPIRED)
        self.assertEqual(fresh.count(), 2)


class ApiTests(WarehouseTestCase):
    def test_a_manager_sets_priority_and_sale_of_a_warehouse(self):
        manager = self.member("manager@example.com", Membership.Role.MANAGER)
        client = self.client_for(manager)

        response = client.patch(
            f"/api/v1/warehouses/{self.second.id}/",
            {"priority": 5, "sellable": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()["priority"], response.json()["sellable"]), (5, False))
        names = [w["name"] for w in client.get("/api/v1/warehouses/").json()]
        self.assertEqual(names, ["Returns", "Alpha second", "Zeta main"])  # by priority
        created = client.post(
            "/api/v1/warehouses/", {"name": "Outlet", "priority": 50}, format="json"
        ).json()
        self.assertEqual((created["priority"], created["sellable"]), (50, True))

    def test_a_seller_cannot_change_a_warehouse(self):
        seller = self.member("seller@example.com", Membership.Role.SALES)

        response = self.client_for(seller).patch(
            f"/api/v1/warehouses/{self.main.id}/", {"sellable": False}, format="json"
        )

        self.assertEqual(response.status_code, 403)
        self.main.refresh_from_db()
        self.assertTrue(self.main.sellable)

    def test_the_order_shows_its_allocations(self):
        self.stock(self.main, self.mug, 3)
        self.stock(self.second, self.mug, 4)
        order = self.move(self.order((self.mug, 5)), Order.Status.CONFIRMED)

        body = self.client_for(self.owner).get(f"/api/v1/orders/{order.id}/").json()

        self.assertIsNone(body["warehouse_name"])
        self.assertEqual(
            sorted((a["warehouse_name"], a["sku"], a["quantity"]) for a in body["allocations"]),
            [("Alpha second", "MUG-1", 2), ("Zeta main", "MUG-1", 3)],
        )

    def test_owners_set_the_reservation_period(self):
        client = self.client_for(self.owner)
        self.assertEqual(
            client.get("/api/v1/orders/settings/").json(), {"panel_order_expiry_days": 14}
        )

        response = client.patch(
            "/api/v1/orders/settings/", {"panel_order_expiry_days": 7}, format="json"
        )

        self.assertEqual(response.json(), {"panel_order_expiry_days": 7})
        self.org.refresh_from_db()
        self.assertEqual(self.org.panel_order_expiry_days, 7)
        entry = ActivityEntry.objects.get(organization=self.org)
        self.assertEqual(entry.changes, {"panel_order_expiry_days": [14, 7]})
        manager = self.member("manager@example.com", Membership.Role.MANAGER)
        denied = self.client_for(manager).patch(
            "/api/v1/orders/settings/", {"panel_order_expiry_days": 0}, format="json"
        )
        self.assertEqual(denied.status_code, 403)
