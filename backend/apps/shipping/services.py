"""Shipments: create them at the carrier, read tracking, move the order along.

Locking rule (as for payments): lock the order first, then the shipment. Carrier calls
(network) run outside any transaction: a shipment is saved as `pending` first, the carrier
is called, then the result is saved.

The order follows its shipments: the first shipment on its way moves a `processing` order
to `shipped`; when every shipment is delivered, a `shipped` order becomes `completed`.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from backend.apps.events.services import record_event
from backend.apps.orders.models import Order
from backend.apps.orders.services import OrderRuleError, change_status
from backend.apps.shipping.carriers import (
    Carrier,
    CarrierError,
    CarrierService,
    ShipmentRequest,
    TrackingUpdate,
    get_carrier,
)
from backend.apps.shipping.models import Shipment, ShipmentEvent

logger = logging.getLogger(__name__)

MANUAL = "manual"
SHIPPABLE = (Order.Status.PROCESSING, Order.Status.SHIPPED)
ON_ITS_WAY = (
    Shipment.Status.IN_TRANSIT,
    Shipment.Status.READY_FOR_PICKUP,
    Shipment.Status.DELIVERED,
)
# Statuses a carrier update may set; pending and failed belong to shipment creation.
TRACKED = frozenset(Shipment.Status.values) - {Shipment.Status.PENDING, Shipment.Status.FAILED}
# What the merchant may set for carriers without tracking.
MANUAL_STATUSES = (Shipment.Status.DELIVERED, Shipment.Status.RETURNED, Shipment.Status.CANCELLED)


class ShipmentError(Exception):
    """The shipment cannot be created or changed; the message is for the merchant."""


# --- Methods and pickup points ---------------------------------------------------------


def method_service(method) -> tuple[Carrier, CarrierService] | None:
    """The carrier service of a shipping method, or None for a method without one."""
    if not method.carrier:
        return None
    carrier = get_carrier(method.carrier)
    service = carrier.service(method.service) if carrier else None
    if carrier is None or service is None:
        return None
    return carrier, service


def method_available(method, store) -> bool:
    """Methods of a carrier that is gone or not set up for the store are not offered."""
    if not method.carrier:
        return True
    found = method_service(method)
    return found is not None and found[0].is_available(store)


def needs_pickup_point(method) -> bool:
    found = method_service(method)
    return found is not None and found[1].pickup_point


def resolve_pickup_point(store, method, point_id: str) -> dict:
    """The pickup point the buyer chose, checked at the carrier (a network call: never
    inside a transaction). Raises ShipmentError when it is not a valid point."""
    found = method_service(method)
    if found is None or not found[1].pickup_point:
        raise ShipmentError("This delivery method has no pickup points.")
    carrier, service = found
    point_id = point_id.strip()
    if not point_id:
        raise ShipmentError("Choose a pickup point.")
    try:
        point = carrier.get_point(store, service.code, point_id)
    except CarrierError as exc:
        raise ShipmentError(str(exc)) from None
    if point is None:
        raise ShipmentError("This pickup point does not exist. Choose another one.")
    return {**point.as_dict(), "carrier": carrier.code, "service": service.code}


def search_pickup_points(store, method, query: str) -> list[dict]:
    found = method_service(method)
    if found is None or not found[1].pickup_point:
        return []
    carrier, service = found
    return [point.as_dict() for point in carrier.search_points(store, service.code, query)[:30]]


# --- Shipments ---------------------------------------------------------------------------


def shipment_summary(shipment: Shipment) -> dict:
    """What the buyer and the panel see of a shipment."""
    carrier = get_carrier(shipment.carrier)
    service = carrier.service(shipment.service) if carrier else None
    return {
        "id": str(shipment.id),
        "carrier": shipment.carrier,
        "carrier_name": carrier.name if carrier else shipment.carrier,
        "service": shipment.service,
        "service_name": service.name if service else shipment.service,
        "status": shipment.status,
        "tracking_number": shipment.tracking_number,
        "tracking_url": shipment.tracking_url,
        "created_at": shipment.created_at.isoformat(),
    }


def order_carrier(order: Order) -> tuple[Carrier, CarrierService]:
    """The carrier and service for the order's shipments (manual without an integration)."""
    code = order.shipping_carrier or MANUAL
    carrier = get_carrier(code)
    service = (
        carrier.service(order.shipping_service if order.shipping_carrier else "address")
        if carrier
        else None
    )
    if carrier is None or service is None:
        raise ShipmentError(f"The carrier {code} is not installed on this server.")
    return carrier, service


def _status_event(shipment: Shipment, old_status: str) -> None:
    record_event(
        event_type="shipment.status_changed",
        aggregate_type="shipment",
        aggregate_id=shipment.id,
        organization_id=shipment.organization_id,
        store_id=shipment.order.store_id,
        payload={
            "order_id": str(shipment.order_id),
            "from_status": old_status,
            "to_status": shipment.status,
            "tracking_number": shipment.tracking_number,
        },
    )


def _follow_order(order: Order, shipment: Shipment) -> None:
    """Move the order along with its shipments. The caller holds the order lock.

    The changes (and the stock taken out when the order ships) are recorded as made by
    the person who created the shipment."""
    actor = shipment.created_by
    if actor is None:
        logger.warning("Order %s not moved: its shipment has no creator.", order.id)
        return
    try:
        if shipment.status in ON_ITS_WAY and order.status == Order.Status.PROCESSING:
            change_status(order, Order.Status.SHIPPED, actor=actor)
        if order.status == Order.Status.SHIPPED:
            live = order.shipments.exclude(
                status__in=(Shipment.Status.FAILED, Shipment.Status.CANCELLED)
            )
            if live.exists() and not live.exclude(status=Shipment.Status.DELIVERED).exists():
                change_status(order, Order.Status.COMPLETED, actor=actor)
    except OrderRuleError as exc:
        logger.warning("Order %s did not follow its shipment: %s", order.id, exc)


def create_shipment(order: Order, *, actor: Any, request: ShipmentRequest) -> Shipment:
    """Create a shipment of the order at its carrier. Returns the shipment; its status is
    `failed` with a reason when the carrier refused it."""
    carrier, service = order_carrier(order)
    parcels = {code for code, _ in service.parcels}
    if parcels and request.parcel not in parcels:
        raise ShipmentError("Choose a parcel size.")
    with transaction.atomic():
        locked = Order.objects.select_for_update().select_related("store").get(pk=order.pk)
        if locked.status not in SHIPPABLE:
            raise ShipmentError("Only orders in processing or shipped can get a shipment.")
        if not locked.shipping_method:
            raise ShipmentError("This order has no delivery.")
        if not carrier.is_available(locked.store):
            raise ShipmentError(f"{carrier.name} is not set up for this store.")
        shipment = Shipment.objects.create(
            organization_id=locked.organization_id,
            order=locked,
            carrier=carrier.code,
            service=service.code,
            parcel=request.parcel if parcels else "",
            pickup_point=locked.pickup_point,
            created_by=actor,
        )

    failure = ""
    start = None
    try:
        start = carrier.create_shipment(shipment, request)
    except CarrierError as exc:
        failure = str(exc)
    except Exception as exc:  # noqa: BLE001 - a carrier outage must not lose the row
        logger.exception("Carrier failed", extra={"shipment_id": str(shipment.id)})
        failure = (
            f"The carrier refused the shipment ({type(exc).__name__}). "
            "The platform team can see the details in the server log."
        )

    with transaction.atomic():
        locked = Order.objects.select_for_update().get(pk=order.pk)
        shipment = Shipment.objects.select_for_update().get(pk=shipment.pk)
        if start is None or start.status not in TRACKED:
            shipment.status = Shipment.Status.FAILED
            shipment.failure_reason = (failure or "The carrier returned no shipment.")[:255]
            shipment.save(update_fields=("status", "failure_reason", "updated_at"))
            return shipment
        shipment.reference = start.reference[:255]
        shipment.tracking_number = start.tracking_number[:100]
        shipment.tracking_url = (
            request.tracking_url.strip()
            if carrier.manual_status
            else carrier.tracking_url(shipment)
        )[:500]
        shipment.status = start.status
        shipment.save()
        _status_event(shipment, Shipment.Status.PENDING)
        _follow_order(locked, shipment)
    return shipment


def apply_updates(shipment: Shipment, updates: list[TrackingUpdate]) -> bool:
    """Store tracking updates once each and set the shipment's status from the latest.
    Returns True when the status changed. Safe to repeat with the same updates."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=shipment.order_id)
        shipment = Shipment.objects.select_for_update().get(pk=shipment.pk)
        shipment.checked_at = timezone.now()
        if shipment.status in (Shipment.Status.PENDING, Shipment.Status.FAILED):
            shipment.save(update_fields=("checked_at",))
            return False
        for update in updates:
            if update.status not in TRACKED:
                logger.warning("Unknown shipment status %r ignored", update.status)
                continue
            try:
                with transaction.atomic():
                    ShipmentEvent.objects.create(
                        shipment=shipment,
                        event_id=update.event_id[:255],
                        status=update.status,
                        description=update.description[:255],
                        occurred_at=update.occurred_at,
                    )
            except IntegrityError:
                continue  # already stored: carriers repeat updates
        fields = ["checked_at"]
        number = next(
            (update.tracking_number for update in reversed(updates) if update.tracking_number),
            "",
        )[:100]
        if number and number != shipment.tracking_number:
            # Carriers that create shipments asynchronously give the number later.
            shipment.tracking_number = number
            carrier = get_carrier(shipment.carrier)
            shipment.tracking_url = (carrier.tracking_url(shipment) if carrier else "")[:500]
            fields += ["tracking_number", "tracking_url", "updated_at"]
        latest = shipment.events.order_by("-occurred_at", "-created_at").first()
        if latest is None or latest.status == shipment.status:
            shipment.save(update_fields=fields)
            return False
        old_status = shipment.status
        shipment.status = latest.status
        shipment.save(update_fields={*fields, "status", "updated_at"})
        _status_event(shipment, old_status)
        _follow_order(order, shipment)
    return True


def set_manual_status(shipment: Shipment, status: str) -> bool:
    """The merchant's status for a carrier without tracking (delivered, returned, ...)."""
    carrier = get_carrier(shipment.carrier)
    if carrier is None or not carrier.manual_status:
        raise ShipmentError("This carrier reports the status itself.")
    if status not in MANUAL_STATUSES:
        raise ShipmentError("Choose delivered, returned or cancelled.")
    if shipment.status in Shipment.FINAL:
        raise ShipmentError("This shipment is closed.")
    update = TrackingUpdate(
        event_id=f"manual-{status}", status=status, occurred_at=timezone.now(), description=""
    )
    return apply_updates(shipment, [update])


def refresh_shipment(shipment: Shipment) -> bool:
    """Read tracking from the carrier (network call outside the lock) and apply it."""
    carrier = get_carrier(shipment.carrier)
    if carrier is None or shipment.status in Shipment.FINAL or not shipment.reference:
        return False
    try:
        updates = carrier.refresh(shipment)
    except Exception:  # noqa: BLE001 - one carrier outage must not stop the others
        logger.exception("Tracking refresh failed", extra={"shipment_id": str(shipment.id)})
        Shipment.objects.filter(pk=shipment.pk).update(checked_at=timezone.now())
        return False
    return apply_updates(shipment, updates)


def refresh_open_shipments(now=None, batch: int = 200) -> int:
    """For the beat task: refresh open shipments not checked for a while (oldest first)."""
    now = now or timezone.now()
    due = now - timedelta(minutes=settings.SHIPPING_REFRESH_MINUTES)
    shipments = (
        Shipment.objects.exclude(status__in=(*Shipment.FINAL, Shipment.Status.PENDING))
        .exclude(reference="")
        .filter(Q(checked_at__isnull=True) | Q(checked_at__lt=due))
        .order_by("checked_at")[:batch]
    )
    changed = 0
    for shipment in shipments:
        changed += refresh_shipment(shipment)
    return changed


def process_webhook(carrier: Carrier, request) -> int:
    """Apply a carrier's webhook. Unknown shipments are ignored (logged)."""
    by_reference: dict[str, list[TrackingUpdate]] = defaultdict(list)
    for item in carrier.parse_webhook(request):
        by_reference[item.reference].append(item.update)
    changed = 0
    for reference, updates in by_reference.items():
        shipment = Shipment.objects.filter(carrier=carrier.code, reference=reference).first()
        if shipment is None:
            logger.warning("Webhook for an unknown shipment", extra={"carrier": carrier.code})
            continue
        changed += apply_updates(shipment, updates)
    return changed
