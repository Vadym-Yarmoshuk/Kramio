# Sales reports

**Sales → Reports** in the panel shows the sales of the selected store for a period. Owners,
admins, managers and accountants see it (capability `view_reports`). Other roles do not
see the page, and the API answers 403.

## Period

Choose a preset (last 30 days, this month, last month, this year) or two dates. Both days
are included. A report covers at most 366 days. Days follow the store's time zone.

## What counts as a sale

The same rules as the overview:

- Draft and cancelled orders are not sales. Every other status counts.
- An order belongs to the day it was placed.
- **Gross** is what the buyer pays: items minus the order discount plus shipping.
- **Net** and **VAT** come from the order's VAT breakdown per rate (`tax_breakdown`).
- **Refunds** are the successful refunds of the orders in the period, whenever the money
  went back. Pending and failed refunds do not count.
- **After refunds** is gross minus refunds.

## Views

| Tab | One row per | Columns |
|---|---|---|
| Over time | Day, week (from Monday) or month; periods without sales show zeros | Orders, net, VAT, gross, refunds, after refunds |
| Products | Variant (SKU) | Quantity, net, VAT, gross |
| Payments | Payment provider | Orders, net, VAT, gross, refunds, after refunds |

- **Products** uses item prices before the order discount and without shipping. Its
  totals differ from the other tabs. VAT is computed per item rate.
- **Payments** puts an order under the provider that collected the money. An unpaid order
  goes under its last payment attempt. An order without any payment (for example a panel
  order) is under "No payment in the system".

## CSV

**Export CSV** downloads the open tab with the same period. The file has one row per period,
variant or provider, and a `currency` column. With the semicolon separator, decimals use a
comma (Excel with Polish settings). The file holds no personal data.

## VAT of panel orders

Orders created in the panel now store VAT like checkout orders. Each item gets the
product's rate or the store's rate, and the order gets its VAT breakdown. Panel orders
created before this change have no breakdown. The report shows VAT 0 for them.

The report helps with bookkeeping. It is not a tax record. An accountant must confirm the
VAT figures and the way refunds are dated before you use them in tax returns.

## API

| Endpoint | Returns |
|---|---|
| `GET /api/v1/reports/sales/periods/` | `totals` and `rows` per period (`group`: `day`, `week`, `month`) |
| `GET /api/v1/reports/sales/products/` | `totals` and `rows` per variant |
| `GET /api/v1/reports/sales/payments/` | `totals` and `rows` per provider (`provider` empty: no payment) |
| `GET /api/v1/reports/sales/export/` | CSV; `report` is `periods`, `products` or `payments`; `delimiter` is `comma` or `semicolon` |

Every endpoint takes `store_id` (required), `created_from` and `created_to` (default: the
last 30 days). The rules are in `backend/apps/reports/services.py`.
