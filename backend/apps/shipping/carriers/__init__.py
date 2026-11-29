"""Shipping carriers: the extension point for parcel services (InPost, DPD, ...).

A carrier is an adapter. It lists its services (for example a parcel locker or a courier),
finds pickup points, creates shipments at the carrier, returns labels and translates the
carrier's tracking data into `TrackingUpdate`s. The Core keeps the shipments, applies the
updates once (unique event IDs), changes the order status and sends the emails.

Core carriers: `manual` (the merchant types the tracking number) and `fake` (a simulator
for development and tests, SHIPPING_FAKE_CARRIER=1). Modules register their own carriers
in `AppConfig.ready()` with `register_carrier()`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.http import HttpRequest

    from backend.apps.shipping.models import Shipment
    from backend.apps.stores.models import Store


class CarrierError(Exception):
    """The carrier refused or failed; the message is safe to show to the merchant."""


class InvalidWebhook(Exception):
    """The webhook is not authentic or cannot be read."""


@dataclass(frozen=True)
class CarrierService:
    code: str
    name: str
    # The buyer picks a pickup point (parcel locker, shop) at checkout.
    pickup_point: bool = False
    # Parcel sizes the merchant chooses from when creating a shipment: (code, name).
    parcels: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class PickupPoint:
    id: str
    name: str
    address: tuple[str, ...]
    description: str = ""
    opening_hours: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "address": list(self.address),
            "description": self.description,
            "opening_hours": self.opening_hours,
        }


@dataclass(frozen=True)
class ShipmentStart:
    """What the carrier returned for a new shipment."""

    reference: str
    tracking_number: str = ""
    # Shipment status in Kramio terms (Shipment.Status); usually "created".
    status: str = "created"


@dataclass(frozen=True)
class TrackingUpdate:
    # Unique per shipment: a repeated update (webhook retry, polling) is applied once.
    event_id: str
    status: str  # Shipment.Status
    occurred_at: datetime
    description: str = ""
    # Set when the carrier gives the tracking number later (asynchronous shipment creation).
    tracking_number: str = ""


@dataclass(frozen=True)
class WebhookUpdate:
    reference: str  # the carrier's shipment ID (Shipment.reference)
    update: TrackingUpdate


@dataclass
class ShipmentRequest:
    """Input for `create_shipment`, from the merchant's form and the order."""

    parcel: str = ""
    tracking_number: str = ""
    tracking_url: str = ""
    extra: dict = field(default_factory=dict)


class Carrier(ABC):
    code: str
    name: str
    # The merchant sets the status by hand (no tracking at the carrier).
    manual_status: bool = False
    # The carrier makes shipping labels (`label()`).
    labels: bool = False

    @abstractmethod
    def services(self) -> list[CarrierService]: ...

    def service(self, code: str) -> CarrierService | None:
        return next((service for service in self.services() if service.code == code), None)

    def is_available(self, store: Store) -> bool:
        """Whether stores can use it (for example credentials are set)."""
        return True

    def search_points(self, store: Store, service: str, query: str) -> list[PickupPoint]:
        """Pickup points matching a city, postal code or point name."""
        return []

    def get_point(self, store: Store, service: str, point_id: str) -> PickupPoint | None:
        """One pickup point, to check the buyer's choice at checkout."""
        return None

    @abstractmethod
    def create_shipment(self, shipment: Shipment, request: ShipmentRequest) -> ShipmentStart:
        """Create the shipment at the carrier. Raise CarrierError with a readable reason."""

    def label(self, shipment: Shipment) -> bytes | None:
        """The shipping label as PDF, or None when the carrier has no labels."""
        return None

    def label_ready(self, shipment: Shipment) -> bool:
        """Whether the label can be downloaded now (some carriers make it later)."""
        return bool(shipment.reference)

    def tracking_url(self, shipment: Shipment) -> str:
        return ""

    def refresh(self, shipment: Shipment) -> list[TrackingUpdate]:
        """Tracking updates read from the carrier (polling)."""
        return []

    def parse_webhook(self, request: HttpRequest) -> list[WebhookUpdate]:
        raise InvalidWebhook(f"Carrier {self.code} has no webhooks.")


_REGISTRY: dict[str, Carrier] = {}


def register_carrier(carrier: Carrier) -> None:
    """Register a carrier. Registering the same class again (app reload) replaces it;
    another class with a taken code is an error."""
    existing = _REGISTRY.get(carrier.code)
    if not carrier.code or (existing is not None and type(existing) is not type(carrier)):
        raise ValueError(f"Carrier code {carrier.code!r} is empty or already registered.")
    _REGISTRY[carrier.code] = carrier


def unregister_carrier(code: str) -> None:
    _REGISTRY.pop(code, None)


def get_carrier(code: str) -> Carrier | None:
    return _REGISTRY.get(code)


def registered_carriers() -> list[Carrier]:
    return list(_REGISTRY.values())


def register_core_carriers() -> None:
    from django.conf import settings

    from backend.apps.shipping.carriers.manual import ManualCarrier

    register_carrier(ManualCarrier())
    if settings.SHIPPING_FAKE_CARRIER:
        from backend.apps.shipping.carriers.fake import FakeCarrier

        register_carrier(FakeCarrier())
