"""The "stock.low" event (plan U3.16).

A stock row whose available quantity (on hand minus reserved) falls to the
organization's `low_stock_threshold` or below records the event once. It fires again only
after the quantity rose above the threshold. The model signals cover every change:
orders (reservations and shipments), manual corrections and CSV imports.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_init, post_save

from backend.apps.events.services import record_event

_INITIAL = "_kramio_available_before"
EVENT = "stock.low"


def _available(item) -> int:
    return (item.quantity or 0) - (item.reserved_quantity or 0)


def _remember(sender, instance, **kwargs) -> None:
    setattr(instance, _INITIAL, _available(instance) if instance.pk else None)


def _saved(sender, instance, created, raw=False, **kwargs) -> None:
    from backend.apps.organizations.models import Organization

    before = getattr(instance, _INITIAL, None)
    after = _available(instance)
    setattr(instance, _INITIAL, after)
    if raw:
        return
    threshold = (
        Organization.objects.filter(pk=instance.organization_id)
        .values_list("low_stock_threshold", flat=True)
        .first()
    )
    if not threshold or after > threshold:
        return
    if before is not None and before <= threshold:
        return  # already low: no repeat
    if created and after <= 0:
        return  # a new empty row is not news
    with transaction.atomic():
        record_event(
            event_type=EVENT,
            aggregate_type="stock_item",
            aggregate_id=instance.pk,
            organization_id=instance.organization_id,
            payload={
                "variant_id": str(instance.variant_id),
                "warehouse_id": str(instance.warehouse_id),
                "available": after,
                "threshold": threshold,
            },
        )


def connect() -> None:
    from backend.apps.catalog.inventory_models import StockItem

    post_init.connect(_remember, sender=StockItem, dispatch_uid="notifications-stock-init")
    post_save.connect(_saved, sender=StockItem, dispatch_uid="notifications-stock-save")
