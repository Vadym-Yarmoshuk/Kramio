# Outgoing webhooks

Kramio sends a signed `POST` request to your system when a business event happens, for
example when an order is paid. Use it to start shipping in a warehouse system, to post
an invoice in accounting, or to update an ERP.

## Add an endpoint

Panel → Organization → **Webhooks** → New webhook (owners and admins):

- **Address:** a public `https://` URL of your system.
- **Events:** one or more of the list below.

The **signing secret** (`whsec_...`) is shown once. Store it in your system. Use **New
signing secret** to replace it; the old one stops working at once.

Organization API keys cannot manage webhooks.

## Events

| Event | When |
|---|---|
| `order.created` | An order was created in the panel. |
| `order.placed` | A buyer placed an order in the storefront. |
| `order.paid` | An order was paid. |
| `order.status_changed` | An order's status changed (`details.from_status`, `details.to_status`, `details.allocations`: warehouse, variant and quantity reserved). |
| `order.expired` | An order was cancelled automatically (`details.source`): a storefront order after its payment deadline, or a panel order after the reservation period. |
| `payment.failed` | A payment failed. |
| `payment.refunded` | A payment was refunded, fully or in part (`details.amount`, `details.full`). |
| `shipment.status_changed` | A shipment's status changed. |
| `invoice.issued` | An invoice was issued. |
| `invoice.corrected` | A correction invoice was issued. |
| `webhook.test` | Sent by **Send a test event**. |

## The request

```http
POST /your/path HTTP/1.1
Content-Type: application/json
User-Agent: Kramio-Webhooks/1
Kramio-Event: order.paid
Kramio-Event-Id: 6f1c...      (the same for every attempt and every endpoint)
Kramio-Delivery: 0b9e...      (one event for one endpoint)
Kramio-Signature: t=1764525600,v1=5d41402a...

{
  "id": "6f1c...",
  "type": "order.paid",
  "created_at": "2026-11-30T18:00:00Z",
  "organization_id": "…",
  "store_id": "…",
  "data": {
    "object": { "id": "…", "number": "6F1C2A9B04", "status": "confirmed",
                "payment_status": "paid", "currency": "PLN", "grand_total": "129.00",
                "customer": { "email": "ann@example.com", ... }, "items": [ ... ] },
    "details": { "payment_id": "…" }
  }
}
```

- `data.object` is the order, shipment or invoice **as it is when the event is sent**
  (not when it happened). `data.details` is what the event recorded (for example the old
  and the new status).
- The body has personal data of buyers (email, names). Receive it only over HTTPS and
  keep it as your privacy rules say.

## Check the signature

Compute HMAC-SHA256 of `"<t>." + raw body` with the secret and compare it with `v1`.
Refuse requests older than 5 minutes (replays).

```python
import hashlib
import hmac
import time


def verify(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    parts = dict(item.split("=", 1) for item in header.split(","))
    timestamp = int(parts["t"])
    if abs(time.time() - timestamp) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return hmac.compare_digest(expected.hexdigest(), parts["v1"])
```

```js
import crypto from 'node:crypto';

export function verify(secret, header, rawBody, tolerance = 300) {
  const parts = Object.fromEntries(header.split(',').map((item) => item.split('=')));
  if (Math.abs(Date.now() / 1000 - Number(parts.t)) > tolerance) return false;
  const expected = crypto.createHmac('sha256', secret).update(`${parts.t}.`).update(rawBody).digest('hex');
  return crypto.timingSafeEqual(Buffer.from(expected), Buffer.from(parts.v1));
}
```

Use the **raw** body as received, before you parse the JSON.

## Answer, retries and switching off

- Answer with any `2xx` status within 10 seconds. Do the slow work later (a queue).
- Any other answer, a redirect, a timeout or a connection error is a failed attempt.
  Kramio tries again after 1 min, 5 min, 30 min, 1 h, 3 h, 6 h and 12 h: 8 attempts in
  about a day. Then the delivery is **failed**.
- The same event can come more than once (a retry after a lost answer). Use
  `Kramio-Event-Id` to ignore repeats.
- The order of events is not guaranteed. Use `created_at` and the object's state.
- When an endpoint's requests keep failing for **3 days**, Kramio switches it off and
  emails the owners and admins. Switch it on again in the panel; failed deliveries can be
  sent again from **Deliveries** → Send again.
- Deliveries are kept for 30 days.

## Security

- Only public `https://` addresses are accepted. Kramio resolves the host name before
  each attempt, refuses private, local and link-local addresses (for example
  `169.254.169.254`), connects to the checked address and verifies TLS for the host name.
  Redirects are not followed.
- Local development (`DJANGO_DEBUG=1`) also allows `http://` and Docker addresses
  (`WEBHOOKS_ALLOW_HTTP`, `WEBHOOKS_ALLOW_PRIVATE`). Keep both off in production.

## How it works

The outbox ([events-outbox.md](../events-outbox.md)) calls one handler per event type. It
saves one delivery per endpoint that chose the event (once, even when the handler runs
again) and queues it. The Celery task `integrations.send_webhook` makes an attempt
outside any database lock; the beat task `integrations.retry_webhooks` sends the due
retries every minute. Code: `backend/apps/integrations/webhooks.py`.
