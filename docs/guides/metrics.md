# Metrics (Prometheus)

The backend publishes application metrics in the Prometheus text format. They show at
once when domain events pile up, when a handler gives up, or when payments start to fail.

## The endpoint

`GET /api/metrics/` with the header `Authorization: Bearer <METRICS_TOKEN>`.

- `METRICS_TOKEN` must be at least 32 characters. Without it the endpoint answers 404.
- A wrong or missing token gets 401.
- Prometheus should scrape the backend directly (for example `backend:8000` inside the
  Docker network). The public proxy answers 404 for this path (nginx in the Core, Caddy in
  the Pro deployment).

The values are read from the database at each scrape. Every web process gives the same
answer, so gunicorn needs no multi-process setup. A scrape runs a few `COUNT` queries;
every 30 to 60 seconds is enough.

## Metrics

| Metric | Type | Meaning |
|---|---|---|
| `kramio_build_info{version}` | info | The running version |
| `kramio_outbox_pending_events` | gauge | Domain events not yet handed to a worker queue |
| `kramio_outbox_oldest_pending_seconds` | gauge | Age of the oldest of them (0 when none) |
| `kramio_outbox_failed_deliveries` | gauge | Handler runs that used up their retries ("dead letter") |
| `kramio_outbox_retrying_deliveries` | gauge | Handler runs waiting for a retry |
| `kramio_payments_failed_total` | counter | Failed payment attempts |
| `kramio_payments_pending` | gauge | Payment attempts waiting for the money |
| `kramio_refunds_failed_total` | counter | Refunds the provider refused |
| `kramio_orders_total{source}` | counter | Orders created (`checkout`, `panel`) |
| `kramio_webhook_deliveries_failed_total` | counter | Failed outgoing webhook deliveries |
| `kramio_webhook_endpoints_disabled` | gauge | Webhook endpoints switched off |

The numbers cover the whole platform. They have no organization labels: few time series,
and no data about one merchant.

HTTP request rates and durations come from the reverse proxy (Caddy has Prometheus
metrics). Queue depths come from RabbitMQ's own Prometheus plugin.

## Alert ideas

```promql
# Events wait more than 10 minutes: the worker or the broker is down.
kramio_outbox_oldest_pending_seconds > 600
# A handler gave up: look at the event delivery and fix it.
kramio_outbox_failed_deliveries > 0
# More than 5 failed payments in 15 minutes.
increase(kramio_payments_failed_total[15m]) > 5
```

The Pro deployment has a `monitoring` profile with Prometheus, Grafana, exporters for
PostgreSQL and RabbitMQ, a dashboard and these alerts sent by email.
