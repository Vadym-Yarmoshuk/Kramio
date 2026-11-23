"""Digital delivery rules: storing files, granting deliveries, signed download links."""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import mimetypes
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone

from backend.apps.catalog.media import STORAGE_ERRORS
from backend.apps.catalog.models import Product
from backend.apps.catalog.object_storage import delete_private_object, upload_private_object
from backend.apps.digital.models import DigitalAsset, DigitalDelivery, DownloadRecord
from backend.apps.events.services import record_event
from backend.apps.orders.models import Order

logger = logging.getLogger(__name__)

LINK_SALT = "digital.download"
# Orders whose buyer may download: paid, or paid and then partly refunded.
PAID_STATUSES = (Order.PaymentStatus.PAID, Order.PaymentStatus.PARTIALLY_REFUNDED)
CLOSED_ORDER_STATUSES = (Order.Status.CANCELLED, Order.Status.REFUNDED)


class StorageUnavailable(Exception):
    """The object storage could not store or return a file."""


class DownloadUnavailable(Exception):
    """The buyer may not download now. `code` is stable for clients."""

    MESSAGES = {
        "not_paid": "The order is not paid.",
        "revoked": "Access to this file was revoked.",
        "expired": "The download period has ended.",
        "limit_reached": "The download limit has been reached.",
    }

    def __init__(self, code: str):
        self.code = code
        super().__init__(self.MESSAGES[code])

    def as_dict(self) -> dict[str, str]:
        return {"detail": str(self), "code": self.code}


# --- Files ---------------------------------------------------------------------------


def safe_filename(name: str) -> str:
    """Base name only, without control characters; never empty."""
    cleaned = "".join(ch for ch in Path(name or "").name if ch.isprintable()).strip()
    return cleaned[:255] or "download"


@dataclass(frozen=True)
class StoredFile:
    storage_key: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str


def _store(product: Product, uploaded: Any) -> StoredFile:
    filename = safe_filename(uploaded.name)
    digest = hashlib.sha256()
    for chunk in uploaded.chunks():
        digest.update(chunk)
    extension = Path(filename).suffix.lower()[:16]
    key = (
        f"organizations/{product.organization_id}/stores/{product.store_id}/"
        f"products/{product.id}/digital/{uuid.uuid4().hex}{extension}"
    )
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    try:
        upload_private_object(key=key, file=uploaded, content_type=content_type)
    except STORAGE_ERRORS as exc:
        raise StorageUnavailable from exc
    return StoredFile(key, filename, content_type, uploaded.size, digest.hexdigest())


def _delete_later(storage_key: str) -> None:
    """Delete an object after the transaction commits; a failure only leaves an orphan."""

    def delete() -> None:
        try:
            delete_private_object(storage_key)
        except STORAGE_ERRORS:
            logger.warning("Could not delete digital file %s from storage", storage_key)

    transaction.on_commit(delete)


def create_asset(
    product: Product,
    uploaded: Any,
    *,
    name: str,
    download_limit: int | None,
    access_days: int | None,
    actor: Any,
) -> DigitalAsset:
    stored = _store(product, uploaded)
    try:
        with transaction.atomic():
            return DigitalAsset.objects.create(
                organization_id=product.organization_id,
                product=product,
                name=name or Path(stored.original_filename).stem or stored.original_filename,
                storage_key=stored.storage_key,
                original_filename=stored.original_filename,
                content_type=stored.content_type,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                download_limit=download_limit,
                access_days=access_days,
                created_by=actor,
            )
    except IntegrityError:
        _delete_now(stored.storage_key)
        raise


def _delete_now(storage_key: str) -> None:
    try:
        delete_private_object(storage_key)
    except STORAGE_ERRORS:
        logger.warning("Could not delete digital file %s from storage", storage_key)


def replace_file(asset: DigitalAsset, uploaded: Any) -> DigitalAsset:
    """Upload a new version. Buyers with a delivery download the new version from now on."""
    stored = _store(asset.product, uploaded)
    with transaction.atomic():
        locked = DigitalAsset.objects.select_for_update().get(pk=asset.pk)
        old_key = locked.storage_key
        locked.storage_key = stored.storage_key
        locked.original_filename = stored.original_filename
        locked.content_type = stored.content_type
        locked.size_bytes = stored.size_bytes
        locked.sha256 = stored.sha256
        locked.version += 1
        locked.save()
        _delete_later(old_key)
    return locked


def remove_asset(asset: DigitalAsset) -> str:
    """Delete an asset nobody bought; archive it otherwise (buyers keep their access).
    Returns "deleted" or "archived"."""
    with transaction.atomic():
        locked = DigitalAsset.objects.select_for_update().get(pk=asset.pk)
        if locked.deliveries.exists():
            locked.is_active = False
            locked.save(update_fields=("is_active", "updated_at"))
            return "archived"
        storage_key = locked.storage_key
        locked.delete()
        _delete_later(storage_key)
    return "deleted"


# --- Deliveries ----------------------------------------------------------------------


def order_allows_downloads(order: Order) -> bool:
    return order.payment_status in PAID_STATUSES and order.status not in CLOSED_ORDER_STATUSES


def grant_for_order(order: Order) -> list[DigitalDelivery]:
    """Create a delivery for every digital line and active asset that has none yet.

    Safe to run more than once (the unique constraint makes repeats no-ops). Records
    `digital.delivery.created` when it creates something, so the buyer gets one email.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if not order_allows_downloads(order):
            return []
        items = order.items.filter(product_type=Product.Type.DIGITAL).select_related("variant")
        now = timezone.now()
        created = []
        for item in items:
            assets = DigitalAsset.objects.filter(product_id=item.variant.product_id, is_active=True)
            for asset in assets:
                delivery, was_created = DigitalDelivery.objects.get_or_create(
                    order_item=item,
                    asset=asset,
                    defaults={
                        "organization_id": order.organization_id,
                        "order": order,
                        "download_limit": asset.download_limit,
                        "expires_at": (
                            now + timedelta(days=asset.access_days) if asset.access_days else None
                        ),
                    },
                )
                if was_created:
                    created.append(delivery)
        if created:
            record_event(
                event_type="digital.delivery.created",
                aggregate_type="order",
                aggregate_id=order.id,
                organization_id=order.organization_id,
                store_id=order.store_id,
                payload={"delivery_ids": [str(delivery.id) for delivery in created]},
            )
        return created


def revoke_for_order(order: Order, reason: str) -> int:
    return DigitalDelivery.objects.filter(order=order, status=DigitalDelivery.Status.ACTIVE).update(
        status=DigitalDelivery.Status.REVOKED,
        revoked_reason=reason[:255],
        updated_at=timezone.now(),
    )


def change_delivery(delivery: DigitalDelivery, action: str) -> DigitalDelivery:
    """Merchant actions: `revoke`, `restore` (undo a revoke) or `renew` (reset the
    download counter and start a new access period from today)."""
    with transaction.atomic():
        locked = (
            DigitalDelivery.objects.select_for_update(of=("self",))
            .select_related("asset")
            .get(pk=delivery.pk)
        )
        if action == "revoke":
            locked.status = DigitalDelivery.Status.REVOKED
            locked.revoked_reason = "Revoked by the merchant."
        elif action == "restore":
            locked.status = DigitalDelivery.Status.ACTIVE
            locked.revoked_reason = ""
        elif action == "renew":
            locked.downloads_used = 0
            locked.download_limit = locked.asset.download_limit
            days = locked.asset.access_days
            locked.expires_at = timezone.now() + timedelta(days=days) if days else None
        else:
            raise ValueError(f"Unknown action {action!r}")
        locked.save()
    return locked


def check_available(delivery: DigitalDelivery, *, now: datetime | None = None) -> None:
    """Raise DownloadUnavailable when the buyer may not download this delivery now."""
    now = now or timezone.now()
    if not order_allows_downloads(delivery.order):
        raise DownloadUnavailable("not_paid")
    if delivery.status != DigitalDelivery.Status.ACTIVE:
        raise DownloadUnavailable("revoked")
    if delivery.expires_at is not None and delivery.expires_at <= now:
        raise DownloadUnavailable("expired")
    if delivery.download_limit is not None and delivery.downloads_used >= delivery.download_limit:
        raise DownloadUnavailable("limit_reached")


def availability(delivery: DigitalDelivery) -> str | None:
    """`None` when available, else the DownloadUnavailable code."""
    try:
        check_available(delivery)
    except DownloadUnavailable as exc:
        return exc.code
    return None


# --- Signed links --------------------------------------------------------------------


def link_ttl() -> int:
    return int(getattr(settings, "DIGITAL_LINK_TTL_SECONDS", 300))


def issue_link(delivery: DigitalDelivery) -> tuple[str, datetime]:
    """A download URL that works for `DIGITAL_LINK_TTL_SECONDS`. Each use counts."""
    check_available(delivery)
    token = signing.TimestampSigner(salt=LINK_SALT).sign_object({"d": str(delivery.id)})
    expires_at = timezone.now() + timedelta(seconds=link_ttl())
    return f"/api/v1/storefront/downloads/{token}/", expires_at


def delivery_from_token(token: str) -> DigitalDelivery | None:
    """The delivery a valid, unexpired link points to; `None` for a bad or old link."""
    try:
        data = signing.TimestampSigner(salt=LINK_SALT).unsign_object(token, max_age=link_ttl())
    except signing.BadSignature:  # includes SignatureExpired
        return None
    delivery_id = data.get("d") if isinstance(data, dict) else None
    if not isinstance(delivery_id, str):
        return None
    return DigitalDelivery.objects.select_related("asset", "order").filter(pk=delivery_id).first()


def ip_network(address: str) -> str:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return ""
    prefix = 24 if ip.version == 4 else 48
    return str(ipaddress.ip_network(f"{ip}/{prefix}", strict=False))


def record_download(delivery: DigitalDelivery, *, ip: str, user_agent: str) -> None:
    """Count one download of `delivery.asset` (the version the caller opened) under a row
    lock, so parallel requests cannot exceed the limit."""
    with transaction.atomic():
        locked = (
            DigitalDelivery.objects.select_for_update(of=("self",))
            .select_related("order")
            .get(pk=delivery.pk)
        )
        check_available(locked)
        locked.downloads_used += 1
        locked.save(update_fields=("downloads_used", "updated_at"))
        DownloadRecord.objects.create(
            organization_id=locked.organization_id,
            delivery=locked,
            asset_version=delivery.asset.version,
            ip_network=ip_network(ip),
            user_agent=user_agent[:255],
        )
