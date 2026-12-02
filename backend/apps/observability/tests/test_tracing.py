"""OpenTelemetry tracing (plan U2.5)."""

import logging
import uuid
from unittest import mock

from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from opentelemetry import trace
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from rest_framework.test import APIClient

from backend.apps.accounts.models import User
from backend.apps.events.registry import subscribe
from backend.apps.events.services import process_delivery, record_event
from backend.apps.observability import tracing
from backend.apps.observability.request_id import RequestIDLogFilter
from backend.apps.organizations.models import Membership, Organization

TRACED_EVENT = "test.traced"
seen: list[trace.SpanContext] = []


@subscribe(TRACED_EVENT, name="test.traced_handler", queue="commerce.test")
def traced_handler(event):
    seen.append(trace.get_current_span().get_span_context())


def record(**payload):
    with transaction.atomic():
        return record_event(
            event_type=TRACED_EVENT,
            aggregate_type="test",
            aggregate_id=uuid.uuid4(),
            payload=payload,
        )


class OffTests(TestCase):
    @mock.patch.dict("os.environ", {"OTEL_EXPORTER_OTLP_ENDPOINT": ""})
    def test_tracing_is_off_without_an_endpoint(self):
        self.assertFalse(tracing.init_for("kramio-web"))
        self.assertEqual(tracing.context_carrier(), {})
        self.assertEqual(record().trace_context, {})

    @override_settings(OUTBOX_DISPATCH_ON_COMMIT=False)
    def test_an_event_from_an_older_release_without_context_is_handled(self):
        # Workers on the previous release write events without the column (NULL).
        event = record()
        type(event).objects.filter(pk=event.pk).update(trace_context=None)

        self.assertEqual(process_delivery(str(event.id), "test.traced_handler"), "processed")


@override_settings(OUTBOX_DISPATCH_ON_COMMIT=False)
class TracingTests(TransactionTestCase):
    """A real transaction per test: the database connection opens after instrumenting."""

    exporter = InMemorySpanExporter()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tracing.init_tracing(service="kramio-test", version="test", exporter=cls.exporter)

    @classmethod
    def tearDownClass(cls):
        from opentelemetry.instrumentation.celery import CeleryInstrumentor
        from opentelemetry.instrumentation.django import DjangoInstrumentor
        from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
        from opentelemetry.instrumentation.redis import RedisInstrumentor
        from opentelemetry.instrumentation.requests import RequestsInstrumentor

        for instrumentor in (
            DjangoInstrumentor,
            PsycopgInstrumentor,
            RedisInstrumentor,
            RequestsInstrumentor,
            CeleryInstrumentor,
        ):
            instrumentor().uninstrument()
        tracing._enabled = False
        super().tearDownClass()

    def setUp(self):
        connection.close()  # the next query opens a traced connection
        self.exporter.clear()
        seen.clear()

    def spans(self, **attributes):
        return [
            span
            for span in self.exporter.get_finished_spans()
            if all(span.attributes.get(key) == value for key, value in attributes.items())
        ]

    def test_a_request_is_traced_without_its_query_string(self):
        organization = Organization.objects.create(name="Acme", slug="acme", status="active")
        user = User.objects.create_user(email="owner@example.com")
        Membership.objects.create(
            organization=organization, user=user, role="owner", status="active"
        )
        client = APIClient()
        client.force_login(user)

        response = client.get("/api/v1/stores/", {"code": "secret-code"})

        server = [s for s in self.exporter.get_finished_spans() if s.kind == trace.SpanKind.SERVER]
        self.assertEqual(len(server), 1)
        span = server[0]
        self.assertEqual(span.attributes["http.target"], "/api/v1/stores/")
        self.assertNotIn("secret-code", span.attributes["http.url"])
        self.assertEqual(span.attributes["kramio.request_id"], response["X-Request-ID"])
        queries = [s for s in self.exporter.get_finished_spans() if s.attributes.get("db.system")]
        # The request's own queries are its children (setup queries are separate traces).
        self.assertTrue(any(q.parent and q.parent.span_id == span.context.span_id for q in queries))
        # Values never reach the spans: SQL keeps its placeholders.
        everything = repr([dict(s.attributes) for s in self.exporter.get_finished_spans()])
        self.assertNotIn("owner@example.com", everything)
        self.assertNotIn("secret-code", everything)

    def test_health_probes_are_not_traced(self):
        self.client.get("/api/health/live/")

        self.assertEqual(
            [s for s in self.exporter.get_finished_spans() if s.kind == trace.SpanKind.SERVER], []
        )

    def test_an_outbox_handler_continues_the_trace_of_the_change(self):
        tracer = trace.get_tracer("test")
        with tracer.start_as_current_span("api request") as api:
            event = record(number="A1")
        self.assertIn("traceparent", event.trace_context)

        self.assertEqual(process_delivery(str(event.id), "test.traced_handler"), "processed")

        handler_span = self.spans(**{"kramio.event.type": TRACED_EVENT})[0]
        self.assertEqual(handler_span.kind, trace.SpanKind.CONSUMER)
        self.assertEqual(handler_span.context.trace_id, api.get_span_context().trace_id)
        self.assertEqual(handler_span.parent.span_id, api.get_span_context().span_id)
        self.assertEqual(handler_span.attributes["kramio.handler"], "test.traced_handler")
        self.assertEqual(seen[0].span_id, handler_span.context.span_id)  # the handler runs in it

    def test_log_lines_carry_the_trace(self):
        record_ = logging.makeLogRecord({"msg": "hello"})
        with trace.get_tracer("test").start_as_current_span("work") as span:
            RequestIDLogFilter().filter(record_)

        self.assertEqual(record_.trace_id, format(span.get_span_context().trace_id, "032x"))
        self.assertEqual(record_.span_id, format(span.get_span_context().span_id, "016x"))
        outside = logging.makeLogRecord({"msg": "later"})
        RequestIDLogFilter().filter(outside)
        self.assertIsNone(outside.trace_id)

    def test_outgoing_requests_lose_their_query_string(self):
        span = mock.Mock()
        span.is_recording.return_value = True

        tracing._outgoing_request(span, mock.Mock(url="https://idp.test/token?code=abc&state=x"))

        span.set_attribute.assert_called_once_with("http.url", "https://idp.test/token")
