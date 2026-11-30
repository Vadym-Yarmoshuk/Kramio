# CSV import and export

The panel imports and exports products, stock and orders as CSV files. Use it to move a
catalog from another shop, to change many prices at once, or to give orders to
accounting.

## The files

- **Encoding:** exports are UTF-8 with a BOM, so Excel shows Polish letters. Imports
  accept UTF-8 (with or without a BOM) and Windows-1250 (Excel "CSV" in Polish Windows).
- **Separator:** you choose it on export. With a **semicolon**, decimals use a comma
  (`19,90`), as Excel expects with Polish settings. With a **comma**, decimals use a dot.
  Imports find the separator in the first row and accept both decimal marks.
- **Formulas:** a text cell that starts with `=`, `+`, `-` or `@` gets an apostrophe on
  export (`'=SUM(A1)`), so a spreadsheet does not run it (CSV injection). Imports remove
  this apostrophe again.
- **Limits:** 5 MB and 5000 rows for each import. Split larger files.

## Products

Panel → Products → **Export CSV** / **Import CSV**. The file belongs to the store that is
selected in the panel. Each row is one variant; the SKU is the key.

| Column | Meaning |
|---|---|
| `sku` | Required. A new SKU creates a variant; a known SKU updates it. |
| `product_slug` | Rows with the same slug are one product. Empty: the slug of the variant's product, or made from the name. |
| `product_name` | Required for a new product. |
| `product_type` | `physical` or `digital`. Cannot change after the product is saved. |
| `product_status` | `draft`, `active` or `archived`. |
| `description` | Text. |
| `vat_rate` | Percent, such as `23`. Empty: the store's rate. |
| `categories` | Category slugs, separated by a vertical bar (`tees&#124;mugs`). |
| `variant_status` | `active` or `archived`. |
| `price.<CURRENCY>` | One column for each currency, such as `price.PLN`. |
| `attr.<code>` | Attribute values ([attributes](attributes.md)). A defined product-level attribute goes to the product; other codes go to the variant. |

Rules:

- A column that is not in the file does not change.
- An empty cell clears the value: the description, the VAT rate (back to the store's
  rate), the categories, a price or an attribute. An empty status or type keeps the
  current value. New products start as `draft` and `physical`.
- The product columns must be the same in every row of one product.
- A SKU of a product in another store is an error. A variant cannot move to another
  product.
- Plan limits apply to new products, like in the panel.
- Products without variants are not in the export. Free-text attributes on the product
  level are not in the file and do not change.

Tip: export the products first. The export has all columns, and an import of the same
file changes nothing.

## Stock

Panel → Inventory → **Export CSV** / **Import CSV**.

- Export columns: `sku`, `product`, `warehouse`, `quantity` (on hand), `reserved`.
- The import reads `sku`, `warehouse` (the name) and `quantity`: the **new quantity on
  hand**, not a change. Other columns are ignored.
- Each change is a stock movement with the difference, the reason "CSV import" (plus the
  reason you type) and your name, like a manual adjustment.
- A quantity below the reserved quantity is an error. Digital products have no stock.

## Orders

Panel → Orders → **Export CSV**. Only members who manage orders (Owner, Admin, Manager,
Sales) can export.

- The export uses the store, status and payment filters of the list, and optional dates
  (from, to; in the server's time zone).
- One row per order. The `items` column lists `SKU x quantity`. Amounts: items total,
  discount, shipping, tax and grand total.
- **Personal data:** the file has the buyer's email, name, phone and addresses. Keep it
  safe and delete it when you do not need it. Under GDPR the merchant is responsible for
  this data; ask your data protection specialist which use is allowed.

## The check and the history

- **Check file** reads the whole file and shows the totals (new, changed, unchanged) and
  each error with its row and column. Nothing is saved.
- **Import** saves all rows in one transaction, or none when one row has an error.
- Panel → Organization → **Import and export history** (owners and admins): the last 100
  operations (applied imports and all exports), with the user, the filters and the number of rows.

## API

| Method and path | Capability |
|---|---|
| `GET /api/v1/exchange/products/export/?store_id=&delimiter=` | member |
| `POST /api/v1/exchange/products/import/` (multipart: `file`, `store_id`, `dry_run`) | `manage_catalog` |
| `GET /api/v1/exchange/stock/export/?warehouse_id=&delimiter=` | member |
| `POST /api/v1/exchange/stock/import/` (multipart: `file`, `reason`, `dry_run`) | `adjust_stock` |
| `GET /api/v1/exchange/orders/export/?store_id=&status=&payment_status=&created_from=&created_to=&delimiter=` | `manage_orders` |
| `GET /api/v1/exchange/history/` | `manage_members` |

`dry_run` is `true` by default: send `false` to save. The import answers with
`applied`, `rows`, `totals`, `error_count` and the first 200 `errors`
(`row`, `column`, `message`; row 1 is the header row).
