# Warehouses and reservations

An organization keeps stock in one or more warehouses (**Catalog → Inventory →
Warehouses**). Orders reserve stock when they are confirmed. Shipping takes the
reserved stock out. Cancelling gives it back.

## Priority and sale

Each warehouse has two settings (owners, admins and managers):

- **Priority**: a number from 0 to 1000. Orders take stock from the lowest number first.
- **Sells**: a warehouse that does not sell (returns, repairs) is never used for orders.
  Its stock also does not count for the storefront's "in stock" label. The panel still
  shows it.

New warehouses get priority 100 and sell.

## How an order is reserved

1. The first selling warehouse, by priority, that has every physical line takes the
   whole order. One parcel is enough.
2. When no single warehouse has everything, each line takes what the warehouses have, in
   priority order. The order then comes from several warehouses.
3. When the selling warehouses together do not have enough, the order cannot be
   confirmed. The error names the SKU and how many are available.

The order page shows a **pick list per warehouse**: which SKUs and how many to pack in
each warehouse. Shipping the order takes the stock out of every warehouse on the list.
Cancelling releases it.

The API returns the same list as `allocations` on an order. `warehouse_name` names the
warehouse only when one warehouse holds the whole order. The `order.status_changed` event
(and its webhook) carries `allocations` with the warehouse, variant and quantity.

Orders confirmed before this feature keep their single warehouse: a migration created
their allocation rows.

## Reservation period of panel orders

Storefront orders that are not paid are cancelled after the payment deadline of their
payment method. Orders created in the panel have no payment in the system. They could
hold stock for ever, so they have their own period:

- **Organization → Orders → Reservation period (days)** (owners and admins), default 14.
- A panel order that stays **confirmed** (not paid, not in processing) for that many
  days after its confirmation is cancelled. Its stock is available again.
- The members whose role handles orders get a notification. The buyer gets no email.
- `0` turns this off.

A task runs every hour (`orders.expire_panel_orders`). The event `order.expired` has
`details.source`: `panel` or `checkout`.

## API

| Endpoint | Who |
|---|---|
| `GET /api/v1/warehouses/` (by priority), `POST` with `name`, `priority`, `sellable` | members read; managers and up write |
| `PATCH /api/v1/warehouses/<id>/` (`name`, `priority`, `sellable`) | owners, admins, managers |
| `GET/PATCH /api/v1/orders/settings/` (`panel_order_expiry_days`) | members read; owners and admins write |

The rules are in `backend/apps/orders/services.py` (`reserve_stock`,
`expire_panel_orders`).
