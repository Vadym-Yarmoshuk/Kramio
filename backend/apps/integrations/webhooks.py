"""Outgoing webhooks (plan U2.11): signed POST requests for business events.

- The outbox calls `fan_out` once per event; it saves one delivery per endpoint that
  chose the event (unique per endpoint and event, so a repeated call adds nothing).
- `send` makes one attempt outside any database lock. A failed attempt is retried after
  BACKOFF (8 attempts in about a day); the beat task `integrations.retry_webhooks` picks
  up the due ones.
- An endpoint whose requests keep failing for WEBHOOK_DISABLE_AFTER_DAYS is switched off,
  and the owners and admins get an email.
- Requests go only to public addresses (no SSRF into the private network), the name is
  resolved once and the connection goes to the checked address.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import time
import uuid
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlsplit

import certifi
import urllib3
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

from backend.apps.emails import message as email
from backend.apps.emails.texts import text
from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
from backend.apps.organizations.models import Membership

logger = logging.getLogger(__name__)

EVENT_TYPES = {
    "order.created": "An order was created in the panel.",
    "order.placed": "A buyer placed an order in the storefront.",
    "order.paid": "An order was paid.",
    "order.status_changed": "An order's status changed.",
    "order.expired": (
        "An order was cancelled automatically: a storefront order after its payment "
        "deadline, or a panel order after the organization's reservation period."
    ),
    "payment.failed": "A payment failed.",
    "payment.refunded": "A payment was refunded (fully or in part).",
    "shipment.status_changed": "A shipment's status changed.",
    "invoice.issued": "An invoice was issued.",
    "invoice.corrected": "A correction invoice was issued.",
}
TEST_EVENT = "webhook.test"
MAX_ATTEMPTS = 8
# Wait before attempt 2, 3, ... 8: in total about 23 hours.
BACKOFF = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=1),
    timedelta(hours=3),
    timedelta(hours=6),
    timedelta(hours=12),
)
# An attempt in progress keeps the delivery for this long (a crashed worker frees it).
LEASE = timedelta(minutes=2)
TIMEOUT = urllib3.Timeout(connect=5, read=10)


class WebhookUrlError(ValueError):
    """The URL cannot receive webhooks; the message is for the merchant."""


def new_secret() -> str:
    return f"whsec_{secrets.token_urlsafe(32)}"


# --- Target checks -------------------------------------------------------------------


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_global and not ip.is_multicast


def resolve(url: str) -> tuple[str, str, int, str, str]:
    """(scheme, host, port, path with query, checked IP address) or WebhookUrlError."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    allowed = ("https", "http") if settings.WEBHOOKS_ALLOW_HTTP else ("https",)
    if scheme not in allowed:
        raise WebhookUrlError("Use an https:// address.")
    if parts.username or parts.password:
        raise WebhookUrlError("Do not put a user name or password in the address.")
    host = parts.hostname
    if not host:
        raise WebhookUrlError("The address has no host name.")
    try:
        port = parts.port or (443 if scheme == "https" else 80)
    except ValueError:
        raise WebhookUrlError("The port is not valid.") from None
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError, UnicodeError:
        raise WebhookUrlError("The host name cannot be resolved.") from None
    addresses = sorted({str(info[4][0]) for info in infos})
    if not settings.WEBHOOKS_ALLOW_PRIVATE and not all(_public(a) for a in addresses):
        raise WebhookUrlError("The address points to a private or local network.")
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    return scheme, host, port, path, addresses[0]


# --- Payloads ------------------------------------------------------------------------


def _money(value) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def _order(order_id) -> dict | None:
    from backend.apps.orders.models import Order

    order = (
        Order.objects.filter(pk=order_id)
        .select_related("customer", "store")
        .prefetch_related("items")
        .first()
    )
    if order is None:
        return None
    items = list(order.items.all())
    items_total = sum((item.unit_price * item.quantity for item in items), start=Decimal(0))
    return {
        "id": str(order.id),
        "number": order.number,
        "store_id": str(order.store_id),
        "status": order.status,
        "payment_status": order.payment_status,
        "source": order.source,
        "currency": order.currency,
        "items_total": _money(items_total),
        "discount_total": _money(order.discount_total),
        "shipping_total": _money(order.shipping_total),
        "tax_total": _money(order.tax_total),
        "grand_total": _money(items_total - order.discount_total + order.shipping_total),
        "customer": {
            "email": order.customer.email,
            "first_name": order.customer.first_name,
            "last_name": order.customer.last_name,
        },
        "shipping_method": order.shipping_method,
        "items": [
            {
                "sku": item.sku,
                "name": item.product_name,
                "quantity": item.quantity,
                "unit_price": _money(item.unit_price),
            }
            for item in items
        ],
        "created_at": order.created_at,
    }


def _shipment(shipment_id) -> dict | None:
    from backend.apps.shipping.models import Shipment

    shipment = Shipment.objects.filter(pk=shipment_id).select_related("order").first()
    if shipment is None:
        return None
    return {
        "id": str(shipment.id),
        "order_id": str(shipment.order_id),
        "order_number": shipment.order.number,
        "carrier": shipment.carrier,
        "service": shipment.service,
        "status": shipment.status,
        "tracking_number": shipment.tracking_number,
        "tracking_url": shipment.tracking_url,
    }


def _invoice(model_path: str, invoice_id) -> dict | None:
    from backend.apps.invoices.models import Invoice, InvoiceCorrection

    model = Invoice if model_path == "invoice" else InvoiceCorrection
    invoice = model.objects.filter(pk=invoice_id).first()
    if invoice is None:
        return None
    return {
        "id": str(invoice.id),
        "number": invoice.number,
        "currency": invoice.currency,
        "total_net": _money(invoice.total_net),
        "total_vat": _money(invoice.total_vat),
        "total_gross": _money(invoice.total_gross),
    }


def snapshot(aggregate_type: str, aggregate_id) -> dict | None:
    """The object's current state when the event is sent out."""
    if aggregate_type == "order":
        return _order(aggregate_id)
    if aggregate_type == "shipment":
        return _shipment(aggregate_id)
    if aggregate_type in ("invoice", "invoice_correction"):
        return _invoice(aggregate_type, aggregate_id)
    return None


def envelope(*, event_id, event_type, created_at, organization_id, store_id, obj, details):
    return json.loads(
        json.dumps(
            {
                "id": str(event_id),
                "type": event_type,
                "created_at": created_at,
                "organization_id": str(organization_id),
                "store_id": str(store_id) if store_id else None,
                "data": {"object": obj, "details": details},
            },
            cls=DjangoJSONEncoder,
        )
    )


# --- Fan-out from the outbox ---------------------------------------------------------


def fan_out(event) -> None:
    """Save one delivery per active endpoint that chose this event (safe to repeat)."""
    endpoints = [
        endpoint
        for endpoint in WebhookEndpoint.objects.filter(
            organization_id=event.organization_id, is_active=True
        )
        if event.event_type in endpoint.events
    ]
    if not endpoints:
        return
    payload = envelope(
        event_id=event.id,
        event_type=event.event_type,
        created_at=event.created_at,
        organization_id=event.organization_id,
        store_id=event.store_id,
        obj=snapshot(event.aggregate_type, event.aggregate_id),
        details=event.payload,
    )
    for endpoint in endpoints:
        delivery, created = WebhookDelivery.objects.get_or_create(
            endpoint=endpoint,
            event_id=event.id,
            defaults={
                "organization_id": endpoint.organization_id,
                "event_type": event.event_type,
                "payload": payload,
            },
        )
        if created:
            enqueue(delivery.id)


def send_test(endpoint: WebhookEndpoint) -> WebhookDelivery:
    event_id = uuid.uuid4()
    delivery = WebhookDelivery.objects.create(
        organization_id=endpoint.organization_id,
        endpoint=endpoint,
        event_id=event_id,
        event_type=TEST_EVENT,
        payload=envelope(
            event_id=event_id,
            event_type=TEST_EVENT,
            created_at=timezone.now(),
            organization_id=endpoint.organization_id,
            store_id=None,
            obj=None,
            details={"message": "A test event from Kramio."},
        ),
    )
    enqueue(delivery.id)
    return delivery


def retry(delivery: WebhookDelivery) -> None:
    """Send a failed or pending delivery again now, with a full set of attempts."""
    WebhookDelivery.objects.filter(pk=delivery.pk).update(
        status=WebhookDelivery.Status.PENDING, attempts=0, next_attempt_at=timezone.now()
    )
    enqueue(delivery.id)


def enqueue(delivery_id) -> None:
    from backend.apps.integrations.tasks import send_webhook

    def start():
        try:
            send_webhook.apply_async((str(delivery_id),), retry=False)
        except Exception:  # noqa: BLE001 - the beat task sends it later
            logger.warning(
                "Could not queue webhook delivery %s; the retry task sends it.", delivery_id
            )

    transaction.on_commit(start)


# --- Sending -------------------------------------------------------------------------


def signature(secret: str, timestamp: int, body: bytes) -> str:
    """`t=<unix time>,v1=<hex HMAC-SHA256 of "<t>." + body>` (docs/guides/webhooks.md)."""
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return f"t={timestamp},v1={mac.hexdigest()}"


def _post(endpoint: WebhookEndpoint, delivery: WebhookDelivery) -> tuple[int | None, str]:
    """(HTTP status or None, error text). Connects to the checked IP, never follows
    redirects, and verifies TLS against the host name."""
    try:
        scheme, host, port, path, address = resolve(endpoint.url)
    except WebhookUrlError as exc:
        return None, str(exc)
    body = json.dumps(delivery.payload, separators=(",", ":")).encode()
    timestamp = int(time.time())
    headers = {
        "Host": host if port in (80, 443) else f"{host}:{port}",
        "Content-Type": "application/json",
        "User-Agent": "Kramio-Webhooks/1",
        "Kramio-Event": delivery.event_type,
        "Kramio-Event-Id": str(delivery.event_id),
        "Kramio-Delivery": str(delivery.id),
        "Kramio-Signature": signature(endpoint.secret, timestamp, body),
    }
    if scheme == "https":
        pool: urllib3.HTTPConnectionPool = urllib3.HTTPSConnectionPool(
            address,
            port,
            server_hostname=host,
            assert_hostname=host,
            cert_reqs="CERT_REQUIRED",
            ca_certs=certifi.where(),
            timeout=TIMEOUT,
            retries=False,
        )
    else:
        pool = urllib3.HTTPConnectionPool(address, port, timeout=TIMEOUT, retries=False)
    try:
        with pool:
            response = pool.urlopen(
                "POST", path, body=body, headers=headers, redirect=False, preload_content=False
            )
            response.release_conn()
    except urllib3.exceptions.HTTPError as exc:
        return None, f"{type(exc).__name__}: {exc}"[:500]
    if 200 <= response.status < 300:
        return response.status, ""
    return response.status, f"HTTP {response.status}"


def send(delivery_id) -> str:
    """One attempt for a due delivery. Returns "sent", "failed", "retry" or "skipped"."""
    now = timezone.now()
    with transaction.atomic():
        delivery = (
            WebhookDelivery.objects.select_for_update(skip_locked=True)
            .select_related("endpoint")
            .filter(
                pk=delivery_id,
                status=WebhookDelivery.Status.PENDING,
                next_attempt_at__lte=now,
                endpoint__is_active=True,
            )
            .first()
        )
        if delivery is None:
            return "skipped"
        delivery.next_attempt_at = now + LEASE
        delivery.save(update_fields=("next_attempt_at",))

    started = time.monotonic()
    status, error = _post(delivery.endpoint, delivery)
    elapsed = int((time.monotonic() - started) * 1000)
    return _record(delivery.pk, status, error, elapsed)


def _record(delivery_id, status: int | None, error: str, elapsed_ms: int) -> str:
    now = timezone.now()
    disabled: WebhookEndpoint | None = None
    with transaction.atomic():
        delivery = WebhookDelivery.objects.select_for_update().get(pk=delivery_id)
        endpoint = WebhookEndpoint.objects.select_for_update().get(pk=delivery.endpoint_id)
        delivery.attempts += 1
        delivery.response_status = status
        delivery.last_error = error
        delivery.history = [
            *delivery.history,
            {"at": now.isoformat(), "status": status, "error": error, "ms": elapsed_ms},
        ][-MAX_ATTEMPTS * 2 :]
        if not error:
            delivery.status = WebhookDelivery.Status.SUCCEEDED
            delivery.delivered_at = now
            endpoint.failing_since = None
            endpoint.last_success_at = now
            result = "sent"
        else:
            if delivery.attempts >= MAX_ATTEMPTS:
                delivery.status = WebhookDelivery.Status.FAILED
                result = "failed"
            else:
                delivery.next_attempt_at = now + BACKOFF[delivery.attempts - 1]
                result = "retry"
            endpoint.failing_since = endpoint.failing_since or now
            limit = timedelta(days=settings.WEBHOOK_DISABLE_AFTER_DAYS)
            if endpoint.is_active and now - endpoint.failing_since >= limit:
                endpoint.is_active = False
                endpoint.disabled_at = now
                disabled = endpoint
        delivery.save()
        endpoint.save(
            update_fields=("failing_since", "last_success_at", "is_active", "disabled_at")
        )
        if disabled is not None:
            endpoint_id = disabled.pk
            transaction.on_commit(lambda: notify_disabled(endpoint_id))
    return result


def notify_disabled(endpoint_id) -> None:
    endpoint = WebhookEndpoint.objects.filter(pk=endpoint_id).first()
    if endpoint is None:
        return
    recipients = list(
        Membership.objects.filter(
            organization_id=endpoint.organization_id,
            status=Membership.Status.ACTIVE,
            role__in=(Membership.Role.OWNER, Membership.Role.ADMIN),
            user__is_service_account=False,
        ).values_list("user__email", flat=True)
    )
    if not recipients:
        return
    from backend.apps.notifications.models import Notification
    from backend.apps.notifications.services import notify
    from backend.apps.tenancy.capabilities import Capability

    notify(
        endpoint.organization_id,
        Notification.Kind.WEBHOOK_DISABLED,
        capabilities=(Capability.MANAGE_MEMBERS,),
        params={"url": endpoint.url},
        link="/organization",
    )
    brand = email.platform_brand()
    lang = brand.language
    body = text(
        lang,
        "webhook_off.body",
        url=endpoint.url,
        days=settings.WEBHOOK_DISABLE_AFTER_DAYS,
        app=brand.name,
    )
    email.send(
        brand,
        to=recipients,
        subject=text(lang, "webhook_off.subject"),
        blocks=[
            email.Paragraph(body),
            email.Paragraph(text(lang, "webhook_off.fix")),
            email.Button(text(lang, "webhook_off.open"), f"{settings.APP_BASE_URL}/organization"),
        ],
    )


def due_deliveries(limit: int = 200) -> list:
    return list(
        WebhookDelivery.objects.filter(
            status=WebhookDelivery.Status.PENDING,
            next_attempt_at__lte=timezone.now(),
            endpoint__is_active=True,
        )
        .order_by("next_attempt_at")
        .values_list("pk", flat=True)[:limit]
    )
