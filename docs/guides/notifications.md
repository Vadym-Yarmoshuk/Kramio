# Notifications

The bell in the panel header shows the member's notifications in the selected
organization, newest first, with the number of unread ones. The panel checks for new ones
every minute. Click a notification to open the order, the inventory or the organization
page; it becomes read. **Mark all as read** clears the count.

## What members get

| Notification | When | Who (role) |
|---|---|---|
| New order | A buyer places an order in the storefront | Owner, admin, manager, sales |
| Payment failed | The provider reports a failed payment | + accountant |
| Payment needs a decision | A payment arrives for an expired or cancelled order | + accountant |
| Refund | A payment is refunded | + accountant |
| Low stock | The available quantity of a variant in a warehouse falls to the threshold | Owner, admin, manager, warehouse |
| Webhook endpoint switched off | Deliveries failed for `WEBHOOK_DISABLE_AFTER_DAYS` | Owner, admin |

Each member has their own copy and their own "read" state. API keys get nothing.

## Low stock

Organization → **Notifications** (owners and admins) sets the threshold (default 5; 0
turns it off). The notification comes once, when the available quantity (on hand minus
reserved) falls to the threshold or below. It comes again only after the stock rose
above the threshold. Reservations at checkout, shipments, manual corrections and CSV
imports all count.

## How it works

- Outbox events (`order.placed`, `payment.failed`, `payment.needs_review`,
  `payment.refunded` and the new `stock.low`) reach handlers in
  `backend/apps/notifications/handlers.py`. Each creates one row per recipient. A
  repeated event adds nothing (unique `event_id` and user).
- `stock.low` comes from the stock model's signals (`notifications/stock.py`).
- Rows are deleted after `NOTIFICATION_RETENTION_DAYS` (default 90, daily task
  `notifications.purge`). They are not in the activity log.
- API: `GET /api/v1/notifications/` (latest 20 and the unread count),
  `POST /api/v1/notifications/read/` (`{"ids": [...]}`, or `{}` for all),
  `GET/PATCH /api/v1/notifications/settings/`.

To add a notification: record an event, subscribe a handler that calls
`notifications.services.notify()` with the capabilities of the recipients, and add the
text under `notifications.kinds` in `en.json` and `pl.json`.
