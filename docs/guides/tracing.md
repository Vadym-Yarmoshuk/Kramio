# Tracing (OpenTelemetry)

Kramio can send traces over OTLP to any OpenTelemetry backend: Jaeger, Grafana Tempo,
Honeycomb, Datadog, the OpenTelemetry Collector and others. A trace shows where a slow
request or task spends its time.

## What is traced

| Part | Spans |
|---|---|
| Django | Every HTTP request (not the health probes `api/health/...`) |
| Celery | Sending and running each task (worker and Beat) |
| PostgreSQL (psycopg) | Every SQL statement, with placeholders and without values |
| Valkey | Every command, sanitised |
| Outgoing HTTP (`requests`) | Calls to Keycloak, payment providers, carriers |
| Outbox | Each handler of a domain event (`outbox <event> <handler>`) |

**One trace from the API to the worker.** `record_event()` saves the W3C trace context
(`traceparent`) of the change in the outbox row. The worker runs the handler in a span
that is a child of that request span, with a link to the Celery task. A buyer's checkout
and the confirmation email it causes appear in one trace.

Every server span has `kramio.request_id`, the same ID as the `X-Request-ID` header and
the logs. Every JSON log line has `trace_id` and `span_id` when it was written inside a
span, so a log line leads to its trace.

## Turning it on

Tracing is off until `OTEL_EXPORTER_OTLP_ENDPOINT` (or
`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`) is set. Without it, Kramio creates no spans and
loads no instrumentation.

The standard OpenTelemetry variables apply:

| Variable | Example | Effect |
|---|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://otel-collector:4318` | Where spans go (OTLP over HTTP) |
| `OTEL_EXPORTER_OTLP_HEADERS` | `x-honeycomb-team=...` | Authentication for a hosted backend |
| `OTEL_TRACES_SAMPLER` | `parentbased_traceidratio` | How to sample |
| `OTEL_TRACES_SAMPLER_ARG` | `0.1` | Keep 10% of traces |
| `OTEL_SERVICE_NAME` | `shop-web` | Overrides the service name |
| `OTEL_SDK_DISABLED` | `true` | Off even with an endpoint |

Service names: `kramio-web` (Django), `kramio-worker` (Celery workers), `kramio-beat`.
Each process starts tracing itself: the WSGI or ASGI application, `manage.py`, and each
Celery worker process after the fork.

Sample in production: tracing every request costs CPU and storage.
`parentbased_traceidratio` with `0.05` to `0.2` is a common start.

## Locally with Jaeger

1. `just traces` starts Jaeger (profile `tools`) at <http://localhost:16686>.
2. Put `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` in `.env`.
3. `just up` recreates the backend and Celery containers with the new variable.

Then open the panel, place an order and find the trace in Jaeger (service `kramio-web`).

## Personal data

Spans carry no personal data:

- URLs lose their query string (it can hold a sign-in `code`).
- SQL statements keep their placeholders; parameter values are not recorded.
- Valkey commands are sanitised by the instrumentation.
- Task arguments and request or response bodies are not recorded.

If you add your own spans, do not put emails, names or addresses in their attributes.
The code is in `backend/apps/observability/tracing.py`.
