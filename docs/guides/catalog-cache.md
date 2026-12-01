# Catalog cache

The public catalog API keeps its answers in Valkey: the product list (each query
separately), product pages, categories and the store facts. A repeated request reads one
row (the store) instead of the catalog queries.

## Changes show at once

Every organization has a catalog version in Valkey. A saved or deleted row of these
models raises the version:

- products, variants, prices, images, product categories;
- categories, attributes and their values;
- warehouses and stock (a reservation at checkout too);
- the store (name, tagline, colour, logo).

The store and its organization are looked up on every request, outside the cache. A
store that is no longer active, or a suspended organization, disappears at once.

Cache keys contain the version, so the first request after a change builds a new answer.
The version rises at once and again when the transaction commits. The second time covers
a request that reads the old rows between the change and the commit.

The signals cover the panel, CSV imports, API keys, orders and the Django admin. Code that
writes with `QuerySet.update()` or `bulk_create()` sends no signals. It must call
`backend.apps.catalog.cache.invalidate(organization_id)`, as the attribute value rename
does. Otherwise its changes show after the TTL at the latest.

## Time to live and HTTP caching

- `CATALOG_CACHE_SECONDS` (default 300) is the longest time an answer stays in Valkey.
- Answers have an `ETag` (a hash of the body) and `Cache-Control: public, no-cache`.
  Browsers keep the answer and ask again with `If-None-Match`. An unchanged answer is
  `304` without a body. Weak ETags (`W/`, after gzip) also match.
- `X-Catalog-Cache: hit` or `miss` shows where the answer came from.
- Only `200` answers are cached. Errors (`400`, `404`) are always built again.

## Code

`backend/apps/catalog/cache.py` (`cached_json`, `invalidate`, the watched models) and the
storefront views in `backend/apps/carts/storefront_api.py`.
