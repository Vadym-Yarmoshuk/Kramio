"""Application metrics for Prometheus (plan U2.4).

`GET /api/metrics` with `Authorization: Bearer <METRICS_TOKEN>` returns the Prometheus
text format; without METRICS_TOKEN the endpoint answers 404. Values are read from the
database when Prometheus scrapes, so every process gives the same answer and gunicorn needs
no multi-process setup.

The numbers cover the whole platform, without organization labels: few time series, and
nothing about any one merchant leaves. HTTP request metrics come from Caddy, queue depths
from RabbitMQ (deployment, Pro).
"""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from typing import Any

from django.conf import settings
from django.db.models import Count, Min
from django.http import Http404, HttpRequest, HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


def _families() -> Iterator[Any]:
    from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, InfoMetricFamily

    from backend.apps.events.models import EventDelivery, OutboxEvent
    from backend.apps.integrations.models import WebhookDelivery, WebhookEndpoint
    from backend.apps.orders.models import Order
    from backend.apps.payments.models import Payment, Refund

    yield InfoMetricFamily(
        "kramio_build", "Running version", value={"version": settings.APP_VERSION}
    )

    pending = OutboxEvent.objects.filter(published_at__isnull=True).aggregate(
        count=Count("id"), oldest=Min("created_at")
    )
    yield GaugeMetricFamily(
        "kramio_outbox_pending_events",
        "Domain events not yet handed to a worker queue",
        value=pending["count"],
    )
    age = (timezone.now() - pending["oldest"]).total_seconds() if pending["oldest"] else 0.0
    yield GaugeMetricFamily(
        "kramio_outbox_oldest_pending_seconds",
        "Age of the oldest event not yet handed to a worker queue (0 when none)",
        value=max(age, 0.0),
    )
    deliveries = dict(
        EventDelivery.objects.exclude(status=EventDelivery.Status.PROCESSED)
        .values_list("status")
        .annotate(n=Count("id"))
    )
    yield GaugeMetricFamily(
        "kramio_outbox_failed_deliveries",
        "Handler runs that used up their retries (dead letter): they need a person",
        value=deliveries.get(EventDelivery.Status.FAILED, 0),
    )
    yield GaugeMetricFamily(
        "kramio_outbox_retrying_deliveries",
        "Handler runs that failed and wait for a retry",
        value=deliveries.get(EventDelivery.Status.PENDING, 0),
    )

    payments = dict(Payment.objects.values_list("status").annotate(n=Count("id")))
    yield CounterMetricFamily(
        "kramio_payments_failed",
        "Payment attempts that failed",
        value=payments.get(Payment.Status.FAILED, 0),
    )
    yield GaugeMetricFamily(
        "kramio_payments_pending",
        "Payment attempts waiting for the money",
        value=payments.get(Payment.Status.PENDING, 0),
    )
    yield CounterMetricFamily(
        "kramio_refunds_failed",
        "Refunds the provider refused",
        value=Refund.objects.filter(status=Refund.Status.FAILED).count(),
    )

    orders = CounterMetricFamily("kramio_orders", "Orders created, by source", labels=["source"])
    by_source = dict(Order.objects.values_list("source").annotate(n=Count("id")))
    for source in Order.Source.values:
        orders.add_metric([source], by_source.get(source, 0))
    yield orders

    yield CounterMetricFamily(
        "kramio_webhook_deliveries_failed",
        "Outgoing webhook deliveries that failed",
        value=WebhookDelivery.objects.filter(status=WebhookDelivery.Status.FAILED).count(),
    )
    yield GaugeMetricFamily(
        "kramio_webhook_endpoints_disabled",
        "Webhook endpoints switched off after failing for too long",
        value=WebhookEndpoint.objects.filter(is_active=False, disabled_at__isnull=False).count(),
    )


class _Collector:
    def collect(self) -> Iterator[Any]:
        yield from _families()


def render() -> tuple[bytes, str]:
    from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest

    registry = CollectorRegistry(auto_describe=False)
    registry.register(_Collector())
    return generate_latest(registry), CONTENT_TYPE_LATEST


@never_cache
@require_GET
def metrics(request: HttpRequest) -> HttpResponse:
    token = settings.METRICS_TOKEN
    if not token:
        raise Http404
    supplied = request.headers.get("Authorization", "")
    if not hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        response = HttpResponse(status=401)
        response["WWW-Authenticate"] = "Bearer"
        return response
    body, content_type = render()
    return HttpResponse(body, content_type=content_type)
