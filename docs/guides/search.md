# Product search and sorting

The storefront search (`q`) and the panel product list (`search`) use the same search
(`backend/apps/catalog/search.py`).

## What buyers can type

- **Typos:** "kawa etiopa" finds "Kawa Etiopia". Kramio compares the words of the query
  with the words of the name by trigram similarity (`pg_trgm`). A query must have at least
  4 characters for this. Shorter queries match only as text inside the name, description
  or SKU.
- **Polish letters and case:** "zolta" and "ŻÓŁTA" find "Żółta herbata" (`unaccent` and
  `lower` on both sides).
- **SKU:** an exact SKU (any case) finds its product. Part of an SKU does not.
- **Description:** the query as text inside the description also finds the product.

The panel also finds a product by part of its slug.

## Order of the results

With a query, the best matches come first:

1. the exact SKU;
2. a name equal to the query;
3. a name that starts with the query;
4. a name that contains the query;
5. the other names, from the most similar;
6. a match in the description only.

## Sorting in the storefront

The list next to the search field sets `sort`:

| Value | Order |
|---|---|
| `relevance` | Best match (the default with a query) |
| `name` | Name A–Z (the default without a query) |
| `price_asc`, `price_desc` | The lowest price of the product's active variants in the store currency; products without a price come last |
| `newest` | The newest products first |

The API refuses any other value with `400`.

## Database

The migration `catalog.0009` creates the PostgreSQL extensions `pg_trgm` and `unaccent`.
Since PostgreSQL 13, both are "trusted": the owner of the database can create them without
superuser rights. A managed database that does not allow them needs them created once by
its administrator (`CREATE EXTENSION pg_trgm; CREATE EXTENSION unaccent;`).

The search is limited to one store (storefront) or one organization (panel) before the
text comparison, so it needs no trigram index for catalogs of a few thousand products.

## Tune it

`SIMILARITY` (0.45) and `MIN_FUZZY_LENGTH` (4) in `backend/apps/catalog/search.py`. A
lower similarity finds more typos and also more unrelated products.
