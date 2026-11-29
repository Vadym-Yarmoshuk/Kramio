"""Test carrier for local development, demos and tests (SHIPPING_FAKE_CARRIER=1).

It behaves like a parcel service with lockers and couriers: pickup points to search,
tracking numbers, a PDF label, and tracking that moves one step on every refresh
(created → in transit → ready for pickup → delivered). Never enable it in production.
"""

from __future__ import annotations

import hmac
import io
import json
import secrets
from datetime import datetime
from typing import TYPE_CHECKING

from django.utils import timezone
from django.utils.crypto import salted_hmac
from reportlab.lib.pagesizes import A6
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from backend.apps.shipping.carriers import (
    Carrier,
    CarrierService,
    InvalidWebhook,
    PickupPoint,
    ShipmentRequest,
    ShipmentStart,
    TrackingUpdate,
    WebhookUpdate,
)

if TYPE_CHECKING:
    from django.http import HttpRequest

    from backend.apps.shipping.models import Shipment
    from backend.apps.stores.models import Store

PARCELS = (("small", "Small (8 × 38 × 64 cm)"), ("medium", "Medium (19 × 38 × 64 cm)"))
POINTS = tuple(
    PickupPoint(id=point_id, name=name, address=address, description=description)
    for point_id, name, address, description in (
        ("WAW01T", "WAW01T", ("ul. Marszałkowska 10", "00-001 Warszawa"), "Next to the shop"),
        ("WAW02T", "WAW02T", ("ul. Puławska 99", "02-595 Warszawa"), "Petrol station"),
        ("KRK01T", "KRK01T", ("ul. Długa 5", "31-147 Kraków"), "In the passage"),
        ("GDA01T", "GDA01T", ("ul. Grunwaldzka 50", "80-241 Gdańsk"), "Shopping centre"),
        ("POZ01T", "POZ01T", ("ul. Głogowska 1", "60-702 Poznań"), "By the station"),
    )
)
SIGNATURE_HEADER = "X-Fake-Signature"
_SALT = "shipping.fake.webhook"


def sign(body: bytes) -> str:
    return "sha256=" + salted_hmac(_SALT, body, algorithm="sha256").hexdigest()


def signed_webhook(
    reference: str, status: str, event_id: str, tracking_number: str = ""
) -> tuple[bytes, str]:
    """A webhook body and signature, as the fake carrier would send them."""
    body = json.dumps(
        {
            "events": [
                {
                    "id": event_id,
                    "shipment": reference,
                    "status": status,
                    "at": timezone.now().isoformat(),
                    "tracking_number": tracking_number,
                }
            ]
        }
    ).encode()
    return body, sign(body)


# The steps refresh() walks through, per service.
STEPS = {
    "locker": ("in_transit", "ready_for_pickup", "delivered"),
    "courier": ("in_transit", "delivered"),
}


class FakeCarrier(Carrier):
    code = "fake"
    name = "Test carrier (simulator)"
    labels = True

    def services(self) -> list[CarrierService]:
        return [
            CarrierService(code="locker", name="Parcel locker", pickup_point=True, parcels=PARCELS),
            CarrierService(code="courier", name="Courier", parcels=PARCELS),
        ]

    def search_points(self, store: Store, service: str, query: str) -> list[PickupPoint]:
        needle = query.strip().casefold()
        if service != "locker" or len(needle) < 2:
            return []
        return [
            point
            for point in POINTS
            if needle in point.id.casefold()
            or any(needle in line.casefold() for line in point.address)
        ]

    def get_point(self, store: Store, service: str, point_id: str) -> PickupPoint | None:
        if service != "locker":
            return None
        return next((point for point in POINTS if point.id == point_id), None)

    def create_shipment(self, shipment: Shipment, request: ShipmentRequest) -> ShipmentStart:
        number = "".join(secrets.choice("0123456789") for _ in range(24))
        return ShipmentStart(reference=f"fake_{secrets.token_hex(8)}", tracking_number=number)

    def label(self, shipment: Shipment) -> bytes:
        buffer = io.BytesIO()
        page = canvas.Canvas(buffer, pagesize=A6, invariant=1)
        page.setTitle(f"Label {shipment.tracking_number}")
        page.setFont("Helvetica-Bold", 14)
        page.drawString(8 * mm, 135 * mm, "TEST LABEL - NOT FOR SHIPPING")
        page.setFont("Helvetica", 10)
        lines = [
            f"Tracking: {shipment.tracking_number}",
            f"Service: {shipment.service}, parcel: {shipment.parcel or '-'}",
            f"Order: {shipment.order.number}",
        ]
        if shipment.pickup_point:
            lines.append(f"Pickup point: {shipment.pickup_point.get('id', '')}")
        for index, line in enumerate(lines):
            page.drawString(8 * mm, (120 - 7 * index) * mm, line)
        page.showPage()
        page.save()
        return buffer.getvalue()

    def tracking_url(self, shipment: Shipment) -> str:
        return ""

    def refresh(self, shipment: Shipment) -> list[TrackingUpdate]:
        """One more step on every call, as if the parcel moved."""
        steps = STEPS.get(shipment.service, STEPS["courier"])
        done = shipment.events.count()
        if done >= len(steps):
            return []
        return [
            TrackingUpdate(
                event_id=f"fake-{done + 1}",
                status=steps[done],
                occurred_at=timezone.now(),
                description=f"Simulated step {done + 1}",
            )
        ]

    def parse_webhook(self, request: HttpRequest) -> list[WebhookUpdate]:
        signature = request.headers.get(SIGNATURE_HEADER, "")
        if not hmac.compare_digest(signature, sign(request.body)):
            raise InvalidWebhook("Bad signature.")
        try:
            events = json.loads(request.body)["events"]
            return [
                WebhookUpdate(
                    reference=str(event["shipment"]),
                    update=TrackingUpdate(
                        event_id=str(event["id"]),
                        status=str(event["status"]),
                        occurred_at=datetime.fromisoformat(event["at"]),
                        tracking_number=str(event.get("tracking_number") or ""),
                    ),
                )
                for event in events
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidWebhook("Unreadable body.") from exc
