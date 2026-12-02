"""OpenTelemetry tracing (plan U2.5).

Spans for HTTP requests, Celery tasks, SQL (psycopg), Valkey and outgoing HTTP, exported
over OTLP/HTTP. Tracing is off, and costs nothing, until OTEL_EXPORTER_OTLP_ENDPOINT (or
OTEL_EXPORTER_OTLP_TRACES_ENDPOINT) is set; the standard OTEL_* variables then apply
(OTEL_SERVICE_NAME, OTEL_TRACES_SAMPLER, OTEL_TRACES_SAMPLER_ARG, OTEL_EXPORTER_OTLP_HEADERS).

Outbox events carry the W3C trace context of the change that recorded them, so a handler
in the worker shows up in the same trace as the API request (`outbox_span`).

No personal data leaves through spans: query strings are cut from URLs (they can hold
sign-in codes), SQL keeps its placeholders without values, and Valkey commands are
sanitised by the instrumentation.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from opentelemetry import propagate, trace

TRACER = "kramio"
# Probes and metric scrapes run every few seconds; their spans would only be noise.
EXCLUDED_URLS = "api/health,api/metrics"

_enabled = False


def tracing_endpoint() -> str:
    return (
        os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
        or ""
    ).strip()


def enabled() -> bool:
    return _enabled


def _without_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _django_request(span: Any, request: Any) -> None:
    if span.is_recording():
        span.set_attribute("http.url", _without_query(request.build_absolute_uri()))
        span.set_attribute("http.target", request.path)


def _django_response(span: Any, request: Any, response: Any) -> None:
    request_id = getattr(request, "request_id", None)
    if span.is_recording() and request_id:
        span.set_attribute("kramio.request_id", request_id)


def _outgoing_request(span: Any, request: Any) -> None:
    if span.is_recording() and getattr(request, "url", None):
        span.set_attribute("http.url", _without_query(request.url))


def init_tracing(*, service: str, version: str, exporter: Any = None) -> bool:
    """Set up tracing once per process; returns whether it is on.

    Call it in the process that does the work, after any fork: the web server worker
    (wsgi.py, asgi.py, manage.py) and each Celery worker process (config/celery.py).
    Tests pass an in-memory `exporter`.
    """
    global _enabled
    if _enabled:
        return True
    if os.getenv("OTEL_SDK_DISABLED", "").strip().lower() == "true":
        return False
    if exporter is None and not tracing_endpoint():
        return False

    from opentelemetry.instrumentation.celery import CeleryInstrumentor
    from opentelemetry.instrumentation.django import DjangoInstrumentor
    from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

    attributes = {"service.version": version}
    if not os.getenv("OTEL_SERVICE_NAME"):
        attributes["service.name"] = service
    provider = TracerProvider(resource=Resource.create(attributes))  # sampler from OTEL_*
    if exporter is None:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    else:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    DjangoInstrumentor().instrument(
        excluded_urls=EXCLUDED_URLS,
        request_hook=_django_request,
        response_hook=_django_response,
    )
    PsycopgInstrumentor().instrument(enable_commenter=False)
    RedisInstrumentor().instrument()
    RequestsInstrumentor().instrument(request_hook=_outgoing_request, excluded_urls=EXCLUDED_URLS)
    CeleryInstrumentor().instrument()
    _enabled = True
    return True


def init_for(service: str) -> bool:
    """`init_tracing` with the app version from the settings; a no-op without an endpoint."""
    if not tracing_endpoint():
        return False
    from django.conf import settings

    return init_tracing(service=service, version=getattr(settings, "APP_VERSION", "unknown"))


def context_carrier() -> dict[str, str]:
    """The current trace context as W3C headers (`traceparent`), or {} outside a trace."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


@contextmanager
def outbox_span(event: Any, handler_name: str) -> Iterator[Any]:
    """A span for one outbox handler, a child of the span that recorded the event.

    The Celery task that runs the handler is linked, so both traces are one click apart.
    """
    tracer = trace.get_tracer(TRACER)
    parent = propagate.extract(event.trace_context or {})
    current = trace.get_current_span().get_span_context()
    links = [trace.Link(current)] if current.is_valid else []
    with tracer.start_as_current_span(
        f"outbox {event.event_type} {handler_name}",
        context=parent,
        kind=trace.SpanKind.CONSUMER,
        links=links,
        attributes={
            "messaging.system": "kramio.outbox",
            "kramio.event.id": str(event.id),
            "kramio.event.type": event.event_type,
            "kramio.handler": handler_name,
        },
    ) as span:
        yield span


def log_ids() -> tuple[str | None, str | None]:
    """(trace_id, span_id) of the current span as hex, for log lines; (None, None) outside."""
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None, None
    return format(context.trace_id, "032x"), format(context.span_id, "016x")
