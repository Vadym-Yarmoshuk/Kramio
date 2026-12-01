import json
from unittest import mock

from django.core import mail
from django.db import transaction
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.checkout.models import ShippingMethod
from backend.apps.checkout.store_settings import checkout_settings
from backend.apps.checkout.tests import test_checkout
from backend.apps.events import services as events
from backend.apps.orders.models import Order
from backend.apps.orders.services import change_status
from backend.apps.organizations.models import Membership
from backend.apps.payments.services import mark_paid
from backend.apps.shipping.carriers import get_carrier, register_carrier, unregister_carrier
from backend.apps.shipping.carriers.fake import FakeCarrier, signed_webhook
from backend.apps.shipping.models import Shipment
from backend.apps.shipping.services import refresh_open_shipments


@override_settings(CHECKOUT_FAKE_PAYMENTS=True)
class ShippingTestCase(TestCase):
    """The checkout test store; its parcel locker method uses the fake carrier."""

    # The checkout tests' store and helpers (imported as a module: pytest would collect
    # the class itself and run its tests again).
    setUp_checkout = test_checkout.CheckoutTests.setUp
    make_variant = test_checkout.CheckoutTests.make_variant
    add = test_checkout.CheckoutTests.add
    payload = test_checkout.CheckoutTests.payload
    place = test_checkout.CheckoutTests.place

    def setUp(self):
        if get_carrier("fake") is None:
            register_carrier(FakeCarrier())
            self.addCleanup(unregister_carrier, "fake")
        self.setUp_checkout()
        checkout_settings(self.store)
        ShippingMethod.objects.filter(store=self.store, code="parcel_locker").update(
            carrier="fake", service="locker"
        )
        self.panel = APIClient()
        self.panel.force_authenticate(user=self.owner)
        session = self.panel.session
        session["active_organization_id"] = str(self.org.id)
        session.save()

    def locker_order(self, point="WAW01T", **overrides):
        self.add(self.variant)
        response = self.place(shipping_method="parcel_locker", pickup_point_id=point, **overrides)
        self.assertEqual(response.status_code, 201, response.content)
        return Order.objects.get(pk=response.json()["order"]["id"]), response.json()

    def processing(self, order):
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            mark_paid(locked)
            change_status(locked, Order.Status.PROCESSING, actor=self.owner)
        order.refresh_from_db()
        return order

    def ship(self, order, **data):
        return self.panel.post(f"/api/v1/orders/{order.id}/shipments/", data, format="json")

    def deliver(self):
        events.dispatch_pending(enqueue=test_checkout.deliver_inline)


class CheckoutPickupPointTests(ShippingTestCase):
    def test_options_mark_methods_with_pickup_points(self):
        self.add(self.variant)
        options = self.client.get(f"{self.base}/checkout/options/").json()
        flags = {method["code"]: method["pickup_point"] for method in options["shipping_methods"]}
        self.assertEqual(flags, {"courier": False, "parcel_locker": True})

    def test_methods_of_a_missing_carrier_are_not_offered(self):
        ShippingMethod.objects.filter(code="parcel_locker").update(carrier="gone")
        self.add(self.variant)

        options = self.client.get(f"{self.base}/checkout/options/").json()
        response = self.place(shipping_method="parcel_locker", pickup_point_id="WAW01T")

        self.assertEqual([m["code"] for m in options["shipping_methods"]], ["courier"])
        self.assertEqual(response.status_code, 400)

    def test_buyers_search_pickup_points(self):
        url = f"{self.base}/pickup-points/"

        found = self.client.get(url, {"method": "parcel_locker", "q": "warszawa"}).json()
        none = self.client.get(url, {"method": "courier", "q": "warszawa"}).json()
        missing = self.client.get(url, {"method": "nope", "q": "warszawa"})

        self.assertEqual([point["id"] for point in found], ["WAW01T", "WAW02T"])
        self.assertEqual(found[0]["address"], ["ul. Marszałkowska 10", "00-001 Warszawa"])
        self.assertEqual(none, [])
        self.assertEqual(missing.status_code, 404)

    def test_order_keeps_the_chosen_point(self):
        order, data = self.locker_order()

        self.assertEqual((order.shipping_carrier, order.shipping_service), ("fake", "locker"))
        self.assertEqual(order.pickup_point["id"], "WAW01T")
        self.assertEqual(data["order"]["pickup_point"]["name"], "WAW01T")

    def test_a_point_is_required_and_checked_at_the_carrier(self):
        self.add(self.variant)

        missing = self.place(shipping_method="parcel_locker")
        unknown = self.place(shipping_method="parcel_locker", pickup_point_id="XXX99")

        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()["pickup_point_id"], ["Choose a pickup point."])
        self.assertEqual(unknown.status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_a_phone_is_required_for_pickup_points(self):
        self.add(self.variant)

        response = self.place(
            shipping_method="parcel_locker",
            pickup_point_id="WAW01T",
            phone="",
            shipping_address={
                "first_name": "Anna",
                "last_name": "Nowak",
                "line1": "ul. Testowa 1",
                "city": "Warszawa",
                "postal_code": "00-001",
                "country_code": "PL",
            },
        )

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("phone number", response.json()["phone"])

    def test_point_from_another_method_is_ignored_for_couriers(self):
        self.add(self.variant)

        response = self.place(shipping_method="courier", pickup_point_id="WAW01T")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Order.objects.get().pickup_point, {})


class ShipmentTests(ShippingTestCase):
    def test_carrier_shipment_moves_the_order_along(self):
        order, _ = self.locker_order()
        self.processing(order)

        response = self.ship(order, parcel="small")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "created")
        self.assertEqual(len(response.data["tracking_number"]), 24)
        self.assertEqual(response.data["pickup_point"]["id"], "WAW01T")
        self.assertTrue(response.data["has_label"])
        shipment_id = response.data["id"]
        label = self.panel.get(f"/api/v1/shipping/shipments/{shipment_id}/label/")
        self.assertEqual(label["Content-Type"], "application/pdf")

        refresh = f"/api/v1/shipping/shipments/{shipment_id}/refresh/"
        self.assertEqual(self.panel.post(refresh).data["status"], "in_transit")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        self.assertEqual(self.panel.post(refresh).data["status"], "ready_for_pickup")
        self.assertEqual(self.panel.post(refresh).data["status"], "delivered")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.COMPLETED)

        self.deliver()
        subjects = [message.subject for message in mail.outbox]
        self.assertIn(f"Zamówienie {order.number} zostało wysłane", subjects)
        self.assertIn(f"Zamówienie {order.number} czeka na odbiór", subjects)
        shipped = next(m for m in mail.outbox if m.subject.endswith("zostało wysłane"))
        self.assertIn(response.data["tracking_number"], shipped.body)
        ready = next(m for m in mail.outbox if m.subject.endswith("czeka na odbiór"))
        self.assertIn("ul. Marszałkowska 10", ready.body)

    def test_only_processing_or_shipped_orders_get_shipments(self):
        order, _ = self.locker_order()

        response = self.ship(order, parcel="small")

        self.assertEqual(response.status_code, 409)
        self.assertFalse(Shipment.objects.exists())

    def test_parcel_size_is_required(self):
        order, _ = self.locker_order()
        self.processing(order)

        self.assertEqual(self.ship(order).status_code, 409)
        self.assertEqual(self.ship(order, parcel="huge").status_code, 409)

    def test_carrier_failure_keeps_a_failed_shipment(self):
        order, _ = self.locker_order()
        self.processing(order)

        with (
            mock.patch.object(FakeCarrier, "create_shipment", side_effect=RuntimeError("down")),
            self.assertLogs("backend.apps.shipping.services", "ERROR"),
        ):
            response = self.ship(order, parcel="small")

        self.assertEqual(response.data["status"], "failed")
        self.assertIn("RuntimeError", response.data["failure_reason"])
        self.assertNotIn("down", response.data["failure_reason"])
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PROCESSING)

    def test_manual_shipment_for_methods_without_a_carrier(self):
        self.add(self.variant)
        order = Order.objects.get(pk=self.place().json()["order"]["id"])
        self.processing(order)

        options = self.panel.get(f"/api/v1/orders/{order.id}/shipments/options/").data
        response = self.ship(
            order, tracking_number="PL123", tracking_url="https://track.example.com/PL123"
        )

        self.assertEqual(options["carrier"]["code"], "manual")
        self.assertEqual(response.data["status"], "in_transit")
        self.assertEqual(response.data["tracking_url"], "https://track.example.com/PL123")
        self.assertFalse(response.data["has_label"])
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        url = f"/api/v1/shipping/shipments/{response.data['id']}/status/"
        self.assertEqual(
            self.panel.post(url, {"status": "delivered"}, format="json").data["status"],
            "delivered",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.COMPLETED)

    def test_manual_tracking_link_must_use_https(self):
        self.add(self.variant)
        order = Order.objects.get(pk=self.place().json()["order"]["id"])
        self.processing(order)

        response = self.ship(order, tracking_url="http://track.example.com/1")

        self.assertEqual(response.data["status"], "failed")
        self.assertIn("https://", response.data["failure_reason"])

    def test_carrier_shipments_cannot_be_set_by_hand(self):
        order, _ = self.locker_order()
        self.processing(order)
        shipment_id = self.ship(order, parcel="small").data["id"]

        response = self.panel.post(
            f"/api/v1/shipping/shipments/{shipment_id}/status/",
            {"status": "delivered"},
            format="json",
        )

        self.assertEqual(response.status_code, 409)

    def test_viewer_cannot_create_shipments(self):
        order, _ = self.locker_order()
        self.processing(order)
        viewer = User.objects.create_user(email="viewer@example.com", password="x")
        Membership.objects.create(
            organization=self.org, user=viewer, role=Membership.Role.VIEWER, status="active"
        )
        self.panel.force_authenticate(user=viewer)

        self.assertEqual(self.ship(order, parcel="small").status_code, 403)
        self.assertEqual(self.panel.get(f"/api/v1/orders/{order.id}/shipments/").status_code, 200)

    def test_buyer_sees_the_shipment_on_the_order_page(self):
        order, data = self.locker_order()
        self.processing(order)
        tracking = self.ship(order, parcel="small").data["tracking_number"]

        guest = Client().get(
            f"{self.base}/orders/{order.id}/", HTTP_X_ORDER_TOKEN=data["access_token"]
        )

        shipment = guest.json()["shipments"][0]
        self.assertEqual(shipment["tracking_number"], tracking)
        self.assertEqual(shipment["status"], "created")
        self.assertEqual(shipment["service_name"], "Parcel locker")


class TrackingTests(ShippingTestCase):
    def shipment(self):
        order, _ = self.locker_order()
        self.processing(order)
        return Shipment.objects.get(pk=self.ship(order, parcel="small").data["id"])

    def webhook(self, body, signature):
        return Client().post(
            "/api/v1/shipping/webhooks/fake/",
            body,
            content_type="application/json",
            HTTP_X_FAKE_SIGNATURE=signature,
        )

    def test_signed_webhook_is_applied_once(self):
        shipment = self.shipment()
        body, signature = signed_webhook(shipment.reference, "in_transit", "evt-1")

        first = self.webhook(body, signature)
        again = self.webhook(body, signature)

        self.assertEqual(first.json(), {"changed": 1})
        self.assertEqual(again.json(), {"changed": 0})
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, "in_transit")
        self.assertEqual(shipment.events.count(), 1)

    def test_bad_signature_and_unknown_carrier_are_rejected(self):
        shipment = self.shipment()
        body, _ = signed_webhook(shipment.reference, "delivered", "evt-1")

        with self.assertLogs("backend.apps.shipping.api", "WARNING"):
            self.assertEqual(self.webhook(body, "sha256=bad").status_code, 400)
        unknown = Client().post(
            "/api/v1/shipping/webhooks/nope/", body, content_type="application/json"
        )
        self.assertEqual(unknown.status_code, 404)
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, "created")

    def test_carrier_can_give_the_tracking_number_later(self):
        shipment = self.shipment()
        Shipment.objects.filter(pk=shipment.pk).update(tracking_number="")
        body, signature = signed_webhook(shipment.reference, "created", "evt-0", "LATE123")

        self.assertEqual(self.webhook(body, signature).json(), {"changed": 0})

        shipment.refresh_from_db()
        self.assertEqual((shipment.status, shipment.tracking_number), ("created", "LATE123"))

    def test_carriers_answer_address_checks(self):
        self.assertEqual(Client().get("/api/v1/shipping/webhooks/fake/").json(), {"ok": True})
        self.assertEqual(Client().get("/api/v1/shipping/webhooks/nope/").status_code, 404)

    def test_label_waits_until_the_carrier_has_it(self):
        shipment = self.shipment()
        url = f"/api/v1/orders/{shipment.order_id}/shipments/"

        with mock.patch.object(FakeCarrier, "label_ready", return_value=False):
            listed = self.panel.get(url).data[0]
            label = self.panel.get(f"/api/v1/shipping/shipments/{shipment.id}/label/")

        self.assertFalse(listed["has_label"])
        self.assertEqual(label.status_code, 404)

    def test_webhook_changes_shipments_of_its_own_carrier_only(self):
        shipment = self.shipment()
        Shipment.objects.filter(pk=shipment.pk).update(carrier="other")
        body, signature = signed_webhook(shipment.reference, "delivered", "evt-1")

        with self.assertLogs("backend.apps.shipping.services", "WARNING"):
            self.assertEqual(self.webhook(body, signature).json(), {"changed": 0})

        shipment.refresh_from_db()
        self.assertEqual(shipment.status, "created")

    def test_unknown_statuses_are_ignored(self):
        shipment = self.shipment()
        body = json.dumps(
            {
                "events": [
                    {
                        "id": "x",
                        "shipment": shipment.reference,
                        "status": "lost",
                        "at": "2026-01-01T10:00:00+00:00",
                    }
                ]
            }
        ).encode()
        from backend.apps.shipping.carriers.fake import sign

        with self.assertLogs("backend.apps.shipping.services", "WARNING"):
            self.webhook(body, sign(body))

        shipment.refresh_from_db()
        self.assertEqual(shipment.status, "created")

    def test_beat_task_refreshes_due_shipments_only(self):
        shipment = self.shipment()

        self.assertEqual(refresh_open_shipments(), 1)
        self.assertEqual(refresh_open_shipments(), 0)  # checked a moment ago
        shipment.refresh_from_db()
        self.assertEqual(shipment.status, "in_transit")


class ShippingMethodCarrierTests(ShippingTestCase):
    def test_methods_accept_registered_carriers_only(self):
        url = f"/api/v1/stores/{self.store.id}/shipping-methods/"

        good = self.panel.post(
            url, {"name": "Locker 2", "price": "9.99", "carrier": "fake", "service": "locker"}
        )
        unknown = self.panel.post(url, {"name": "X", "price": "1", "carrier": "nope"})
        manual = self.panel.post(url, {"name": "Y", "price": "1", "carrier": "manual"})
        bad_service = self.panel.post(
            url, {"name": "Z", "price": "1", "carrier": "fake", "service": "drone"}
        )

        self.assertEqual(good.status_code, 201, good.data)
        self.assertEqual(unknown.status_code, 400)
        self.assertEqual(manual.status_code, 400)
        self.assertEqual(bad_service.status_code, 400)
        carriers = self.panel.get("/api/v1/shipping/carriers/").data
        self.assertIn("fake", [carrier["code"] for carrier in carriers])
        self.assertNotIn("manual", [carrier["code"] for carrier in carriers])
