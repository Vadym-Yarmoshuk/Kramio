# Lists: bulk actions and saved filters

## Saved filters

The order, product and customer lists have a **Saved filters** button:

- **Save current filters…** keeps the list's filters under a name: on orders the status,
  the payment status and the search; on products and customers the search. Paging and
  other keys are not saved.
- Click a saved filter to apply it again.
- Every member, also a viewer, saves their own filters. Others do not see them.
- Owners and admins can tick **Share with the team**. Every member then sees the filter
  (marked "Team"). Only its author changes it; owners and admins can also delete it.

API: `GET /api/v1/saved-filters/?list=orders`, `POST` with
`{"list", "name", "query", "shared"}`, `PATCH` and `DELETE /api/v1/saved-filters/<id>/`.
A name is unique per member and list (`409` otherwise).

## Bulk actions

The product and order lists of the panel have checkboxes. Select rows (or all rows on
the page with the header checkbox), then choose an action in the bar above the list.

### Actions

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

### Result

Each item changes on its own. Items that cannot take the change stay as they are, and
the result window lists them with the reason (for example "Cannot move an order from
shipped to cancelled."). IDs from another organization are only counted as "not found".
Every change appears in the activity log.

At most 200 items per action.

### API

| Endpoint | Body |
|---|---|
| `POST /api/v1/products/bulk/status/` | `{"product_ids": [...], "status": "active"}` |
| `POST /api/v1/products/bulk/prices/` | `{"product_ids": [...], "mode": "percent" or "set", "value": "10"}` |
| `POST /api/v1/orders/bulk/status/` | `{"order_ids": [...], "status": "processing"}` |

The answer is `{"changed": 2, "skipped": [{"id", "title", "reason"}], "not_found": 0}`.
API keys can use these endpoints with the same roles.
