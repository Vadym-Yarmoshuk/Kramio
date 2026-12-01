"""Panel notifications (plan U3.16)."""

import uuid
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.catalog.inventory_models import StockItem, Warehouse
from backend.apps.catalog.models import Product, ProductVariant
from backend.apps.events.models import OutboxEvent
from backend.apps.notifications import handlers
from backend.apps.notifications.models import Notification
from backend.apps.notifications.services import notify
from backend.apps.orders.models import Customer, Order
from backend.apps.organizations.models import Membership, Organization
from backend.apps.stores.models import Store
from backend.apps.tenancy.capabilities import Capability


class NotificationTestCase(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Acme", slug="acme", status="active")
        self.owner = self.member("owner@example.com", Membership.Role.OWNER)
        self.seller = self.member("seller@example.com", Membership.Role.SALES)
        self.keeper = self.member("keeper@example.com", Membership.Role.WAREHOUSE)
        self.store = Store.objects.create(
            organization=self.org, name="Shop", slug="shop", status=Store.Status.ACTIVE
        )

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

    def kinds_for(self, user):
        return list(Notification.objects.filter(user=user).values_list("kind", flat=True))


class RecipientTests(NotificationTestCase):
    def order(self):
        customer = Customer.objects.create(organization=self.org, email="anna@example.com")
        return Order.objects.create(
            organization=self.org,
            store=self.store,
            customer=customer,
            currency="PLN",
            shipping_total=Decimal("12.00"),
        )

    def event(self, event_type, aggregate_id, payload=None):
        return OutboxEvent(
            id=uuid.uuid4(),
            event_type=event_type,
            aggregate_type="order",
            aggregate_id=aggregate_id,
            organization_id=self.org.id,
            payload=payload or {},
        )

    def test_a_new_order_reaches_the_roles_that_handle_orders(self):
        order = self.order()

        handlers.order_placed(self.event("order.placed", order.id))

        self.assertEqual(self.kinds_for(self.owner), ["order.placed"])
        self.assertEqual(self.kinds_for(self.seller), ["order.placed"])
        self.assertEqual(self.kinds_for(self.keeper), [])
        notice = Notification.objects.get(user=self.seller)
        self.assertEqual(
            notice.params, {"number": order.number, "total": "12.00", "currency": "PLN"}
        )
        self.assertEqual(notice.link, f"/orders/{order.id}")

    def test_a_repeated_event_adds_nothing(self):
        event = self.event("payment.failed", self.order().id)

        handlers.payment_failed(event)
        handlers.payment_failed(event)

        self.assertEqual(Notification.objects.filter(user=self.owner).count(), 1)

    def test_api_keys_and_suspended_members_get_nothing(self):
        Membership.objects.filter(user=self.seller).update(status=Membership.Status.SUSPENDED)
        robot = User.objects.create_user(email="robot@api-keys.invalid", is_service_account=True)
        Membership.objects.create(
            organization=self.org, user=robot, role=Membership.Role.MANAGER, status="active"
        )

        notify(self.org.id, "order.placed", capabilities=(Capability.MANAGE_ORDERS,))

        self.assertEqual(
            set(Notification.objects.values_list("user__email", flat=True)), {"owner@example.com"}
        )


class LowStockTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        product = Product.objects.create(
            organization=self.org, store=self.store, name="Mug", slug="mug", created_by=self.owner
        )
        self.variant = ProductVariant.objects.create(
            organization=self.org, product=product, sku="MUG-1"
        )
        warehouse = Warehouse.objects.create(organization=self.org, name="Main", slug="main")
        self.stock = StockItem.objects.create(
            organization=self.org, warehouse=warehouse, variant=self.variant, quantity=20
        )

    def low_events(self):
        return OutboxEvent.objects.filter(event_type="stock.low")

    def set_free(self, reserved):
        self.stock.reserved_quantity = reserved
        self.stock.save()

    def test_falling_to_the_threshold_records_one_event(self):
        self.set_free(14)  # 6 free
        self.assertFalse(self.low_events().exists())

        self.set_free(15)  # 5 free: the default threshold
        self.set_free(18)  # still low: no repeat

        self.assertEqual(self.low_events().count(), 1)
        self.assertEqual(self.low_events().get().payload["available"], 5)

    def test_it_fires_again_after_the_stock_came_back(self):
        self.set_free(16)
        self.set_free(0)  # restocked
        self.set_free(17)

        self.assertEqual(self.low_events().count(), 2)

    def test_a_zero_threshold_turns_it_off(self):
        Organization.objects.filter(pk=self.org.pk).update(low_stock_threshold=0)

        self.set_free(20)

        self.assertFalse(self.low_events().exists())

    def test_the_warehouse_roles_get_the_notice(self):
        self.set_free(16)
        event = self.low_events().get()

        handlers.stock_low(event)

        self.assertEqual(self.kinds_for(self.keeper), ["stock.low"])
        self.assertEqual(self.kinds_for(self.seller), [])
        notice = Notification.objects.get(user=self.keeper)
        self.assertEqual(notice.params["sku"], "MUG-1")
        self.assertEqual(notice.params["available"], 4)
        self.assertEqual(notice.link, "/inventory")


class ApiTests(NotificationTestCase):
    def test_a_member_sees_and_reads_only_own_notifications(self):
        notify(self.org.id, "order.placed", capabilities=(Capability.MANAGE_ORDERS,))
        notify(self.org.id, "payment.failed", capabilities=(Capability.MANAGE_ORDERS,))
        client = self.client_for(self.seller)

        listed = client.get("/api/v1/notifications/").json()
        first = listed["results"][0]["id"]
        after_one = client.post("/api/v1/notifications/read/", {"ids": [first]}, format="json")
        after_all = client.post("/api/v1/notifications/read/", {}, format="json")

        self.assertEqual(listed["unread"], 2)
        self.assertEqual(after_one.json(), {"unread": 1})
        self.assertEqual(after_all.json(), {"unread": 0})
        # The owner's copies stay unread.
        self.assertEqual(
            self.client_for(self.owner).get("/api/v1/notifications/").json()["unread"], 2
        )

    def test_owners_and_admins_set_the_threshold(self):
        response = self.client_for(self.owner).patch(
            "/api/v1/notifications/settings/", {"low_stock_threshold": 2}, format="json"
        )
        refused = self.client_for(self.seller).patch(
            "/api/v1/notifications/settings/", {"low_stock_threshold": 9}, format="json"
        )

        self.assertEqual(response.json(), {"low_stock_threshold": 2})
        self.assertEqual(refused.status_code, 403)
        self.org.refresh_from_db()
        self.assertEqual(self.org.low_stock_threshold, 2)
