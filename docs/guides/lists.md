# Lists: bulk actions

The product and order lists of the panel have checkboxes. Select rows (or all rows on
the page with the header checkbox), then choose an action in the bar above the list.

## Actions

| List | Action | Who |
|---|---|---|
| Products | **Set status**: active, draft or archived | Owner, admin, manager |
| Products | **Change prices**: by a percentage (for example 10 or -15) or to one amount | Owner, admin, manager |
| Orders | **Set status**, with the same rules as for one order | Owner, admin, manager, sales |

- Prices change for every active variant of the product, in the store currency. With a
  percentage, prices are rounded to 0.01 and a variant without a price in the store
  currency is left out. With one amount, a missing price is created.
- Bringing products back from the archive counts against the plan's product limit.
- Order status changes follow the normal rules: allowed transitions, payment before
  processing or shipping, stock reservation and deduction.

## Result

Each item changes on its own. Items that cannot take the change stay as they are, and
the result window lists them with the reason (for example "Cannot move an order from
shipped to cancelled."). IDs from another organization are only counted as "not found".
Every change appears in the activity log.

At most 200 items per action.

## API

| Endpoint | Body |
|---|---|
| `POST /api/v1/products/bulk/status/` | `{"product_ids": [...], "status": "active"}` |
| `POST /api/v1/products/bulk/prices/` | `{"product_ids": [...], "mode": "percent" or "set", "value": "10"}` |
| `POST /api/v1/orders/bulk/status/` | `{"order_ids": [...], "status": "processing"}` |

The answer is `{"changed": 2, "skipped": [{"id", "title", "reason"}], "not_found": 0}`.
API keys can use these endpoints with the same roles.
