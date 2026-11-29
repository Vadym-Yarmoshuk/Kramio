"""Own delivery or any carrier without an integration: the merchant types the tracking
number and link, and marks the shipment as delivered."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.apps.shipping.carriers import (
    Carrier,
    CarrierError,
    CarrierService,
    ShipmentRequest,
    ShipmentStart,
)

if TYPE_CHECKING:
    from backend.apps.shipping.models import Shipment


class ManualCarrier(Carrier):
    code = "manual"
    name = "Other carrier (tracking number by hand)"
    manual_status = True

    def services(self) -> list[CarrierService]:
        return [CarrierService(code="address", name="Delivery to an address")]

    def create_shipment(self, shipment: Shipment, request: ShipmentRequest) -> ShipmentStart:
        url = request.tracking_url.strip()
        if url and not url.startswith("https://"):
            raise CarrierError("The tracking link must start with https://.")
        # Sent when the merchant records it; no label, no carrier status.
        return ShipmentStart(
            reference="", tracking_number=request.tracking_number.strip(), status="in_transit"
        )

    def tracking_url(self, shipment: Shipment) -> str:
        return shipment.tracking_url
