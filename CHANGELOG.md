# Changelog

All notable changes to the Kramio Core. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased] — 1.0.0

### Added

- Quality base: pytest on PostgreSQL, mypy, Ruff, Vitest, Oxlint, Playwright, GitHub
  Actions CI, Dependabot, `justfile`.
- Shared `tenancy` layer: tenant context, role capabilities, `for_tenant()` querysets,
  plan-limit hook, isolation tests for every panel endpoint; extension points for
  modules (`KRAMIO_EXTENSIONS`, frontend `src/modules`).
- OpenAPI schema with Swagger UI, generated TypeScript client, rate limiting on Valkey,
  JSON logs, request IDs, health checks.
- Payments: provider interface and registry, signed and de-duplicated webhooks, full and
  partial refunds, payment retry, expiry of unpaid orders.
- Digital delivery: versioned files, delivery after payment, signed download links,
  limits, access periods, download history, revocation.
- Platform operator role and `platformOnly` navigation for modules.
- Storefront search and category filter; `seed_demo` and demo mode with nightly reset.
- Consent to immediate delivery of digital products at checkout (EU consumer law).
- Production settings for HTTPS behind a proxy and trusted CSRF origins.
- Documentation: getting started, guides (rebranding, checkout defaults, deployment),
  Polish README, `AGENTS.md`; MIT `LICENSE` and a dependency license review.
- White and Black themes with a theme menu (White, Black, System) in the panel, the
  storefront and the sign-in page. Colours live only in `frontend/src/theme/`: raw scales
  in `tokens.ts`, roles in `colorSchemes.ts`, themed layout parts in `layout.tsx`, the
  `hint` typography variant. `npm run theme:check` (lint and CI) fails on colours outside
  the theme; tests check WCAG contrast in both themes. Guide: `docs/guides/theming.md`.
- Store colours work in both themes and are adjusted to a 3:1 contrast to the page.
- The storefront and the merchant panel are separate frontend apps on separate hosts
  (development: `shop.localhost:8080` and `localhost:8080`), with one backend and one
  database. The panel session cookie never reaches the storefront; the storefront host
  serves only the storefront API. `STOREFRONT_BASE_URL` sets buyer links and the new
  `storefront_url` field of stores. `npm run bundle:check` keeps panel code (Data Grid,
  charts) out of the storefront bundle.
- `docs/improvement-plan.md`: plan after v1.0 (themes, server, new features).
- Storybook 10 (`just storybook`, http://localhost:6006): colour roles, typography, themed
  components and layout parts, `StatusChip`, `StatCard`, `ProductCard` and the logo, with a
  White/Black theme and language switch; built in CI; telemetry off.
- Image renditions: each product image gets WebP copies at 320, 640 and 1280 px (no
  upscaling), made by the worker after the upload (`product_image.uploaded` event). Image
  URLs accept `?w=` and serve the smallest fitting copy or the original; the storefront
  uses `srcset`. `make_image_renditions` fills in existing images; deleting an image or
  resetting the demo removes its copies too.
- Container images and releases: CI builds the backend production image, scans it with
  Trivy (fails on fixable critical and high vulnerabilities) and makes an SBOM. Pushes to
  `main` publish `ghcr.io/<owner>/kramio-backend:edge`; a tag `v1.2.3` publishes `1.2.3`,
  `1.2` and `latest` with provenance and a build attestation, and a GitHub Release with the
  CHANGELOG section and the SBOM. `scripts/release_notes.py` checks that the tag, the
  project versions and the CHANGELOG agree. Guide: `docs/guides/releasing.md`.
- PDF invoices (`backend/apps/invoices`, ReportLab, DejaVu fonts in the image): seller
  settings per store; issued automatically after payment when the buyer asked for one,
  or by hand in the panel for any paid order; numbers per store and year (`FV/1/2026`)
  without gaps, given out under a lock; an immutable snapshot of seller, buyer, lines
  (with the discount per VAT rate and the delivery) and VAT per rate; Polish or English by
  store locale. The buyer gets the PDF by email and on the order page (order token); the
  panel shows and downloads it. Guide: `docs/guides/invoices.md`. Not tax advice; KSeF is
  not included.
- Correction invoices for refunds: every succeeded refund of an invoiced order gets a
  correction in its own series per store and year (`KOR/1/2026`, prefix in the invoice
  settings). The refund is split over the VAT rates in proportion to the gross amount left
  at each rate; the PDF shows the corrected invoice, its items and, per rate, the gross
  before, the change (net, VAT, gross) and the gross after. Refunds made before the
  invoice are corrected when the invoice is issued. The buyer gets the PDF by email and on
  the order page; the panel lists the corrections with their PDFs.
- Notification centre (plan U3.16): a bell in the panel header with the member's
  notifications (new storefront order, failed or doubtful payment, refund, low stock,
  switched-off webhook endpoint), sent by role, each with its own read state. The new
  event `stock.low` fires once when available stock falls to the organization's
  threshold (default 5, Organization → Notifications). Deleted after 90 days
  (`docs/guides/notifications.md`).
- Kubernetes (plan U2.16): a Helm chart in `deploy/helm/kramio`. It runs the backend,
  worker, beat, a migration Job per revision (the app pods wait for it), and Caddy as the
  only public entrance with automatic and on-demand TLS. PostgreSQL, RabbitMQ, Valkey,
  RustFS, Keycloak (both realms) and Mailpit run in the cluster or are replaced by
  managed services. Every pod meets the restricted Pod Security level (non-root,
  read-only root file system for Kramio's containers, no API token); NetworkPolicy lets
  only Caddy accept outside connections; PodDisruptionBudget, optional HPAs,
  `values.schema.json` and `helm test`. A new image `kramio-web`
  (`deploy/web/Dockerfile`, `deploy/web/Caddyfile`): Caddy with the built frontend,
  non-root. Release tags publish it and the chart (`oci://ghcr.io/<owner>/charts/kramio`).
  `just helm-check`, `just kind-up`; the **Helm chart** workflow installs the chart in kind
  and runs `helm test` (`docs/guides/kubernetes.md`).
- Store domains (plan U3.12): a store can open on its own domain (one per store). The
  panel's **Domain** tab shows a TXT record (proof of control) and a CNAME record; a
  background task and **Check now** read DNS (`dnspython`, ISC). An active domain serves
  the storefront with short paths, old `/store/<id>/` links move to it (301), and emails,
  payment returns, sitemaps and canonical URLs use it. Buyer sign-in on a domain goes
  through the platform host and comes back with a one-time token. `ALLOWED_HOSTS` is now
  `"*"`: `HostMiddleware` checks the platform's names (`DJANGO_ALLOWED_HOSTS`) and the
  active store domains. Caddy's on-demand TLS asks `/api/internal/domains/ask/`
  (`docs/guides/custom-domains.md`).
- Prometheus metrics (plan U2.4): `GET /api/metrics/` with a bearer token
  (`METRICS_TOKEN`, off when empty): outbox backlog and age, dead-letter and retrying
  deliveries, failed payments and refunds, orders by source, failed webhook deliveries and
  switched-off endpoints. Platform totals without organization labels; the public proxy
  answers 404 for the path (`docs/guides/metrics.md`).
- Tracing with OpenTelemetry (plan U2.5): spans for Django requests, Celery tasks, SQL,
  Valkey and outgoing HTTP, exported over OTLP when `OTEL_EXPORTER_OTLP_ENDPOINT` is
  set (off otherwise). Outbox events keep the trace context of the change, so a handler
  in the worker is part of the request's trace. Log lines carry `trace_id` and `span_id`.
  No personal data in spans: no query strings, no SQL values. `just traces` starts Jaeger
  locally (`docs/guides/tracing.md`).
- Product reviews (plan U3.11): buyers with an account and a shipped or completed order
  rate a product (1 to 5) and write a review; the store publishes or rejects it (with a
  reason the buyer sees) and can answer publicly. The storefront shows the average, the
  reviews with a "Verified purchase" mark and the stars on product cards; the product page
  has an AggregateRating for search engines. Reviews are in the buyer's data export and
  are deleted with the account (`docs/guides/product-reviews.md`).
- Several warehouses (plan U3.6): each warehouse has a priority and can be kept out of
  sale (returns, repairs). An order takes everything from the first warehouse that has
  it all, otherwise its lines are split over warehouses by priority; the order page shows
  a pick list per warehouse, and shipping and cancelling use it. Panel orders that stay
  confirmed release their stock after the organization's reservation period (default 14
  days) with a notification (`docs/guides/warehouses.md`).
- Accessibility tests (plan U3.20): axe checks key panel and storefront pages for WCAG
  2.1 A and AA problems in both themes (`frontend/e2e/accessibility.spec.ts`).
- Visual tests (plan U3.21): screenshots of every Storybook story in the White and Black
  themes, run in the official Playwright image locally (`just visual`) and in CI
  (`docs/guides/accessibility-and-visual-tests.md`).
- Sales reports (plan U3.18): Sales → Reports for owners, admins, managers and
  accountants (capability `view_reports`). Sales of the selected store per day, week or
  month, per variant and per payment provider, with net, VAT, gross, refunds and the
  amount after refunds; a period of up to 366 days in the store's time zone; CSV export
  of each view (`docs/guides/sales-reports.md`).

- Getting-started checklist (plan U3.17): a card on the overview with six steps for the
  selected store (active store, a product buyers can order, a payment method, own
  delivery methods, terms link, first order). Each step is computed from the data; the
  sample bank account, the sample delivery methods and the test gateway do not count.
  The card disappears when every step is done; owners and admins can hide it
  (`docs/guides/getting-started-checklist.md`).
- Saved list filters (plan U3.14b): every member saves the filters of the order, product
  and customer lists under a name and applies them again; owners and admins can share a
  filter with the team. Only the list's filter keys are kept (`/api/v1/saved-filters/`).
- Bulk actions (plan U3.14a): select rows on the product and order lists, then set the
  product status, change prices (by a percentage or to one amount, in the store
  currency) or set the order status (normal transition rules). Each item changes on its
  own; the result lists the unchanged ones with the reason. At most 200 items
  (`docs/guides/lists.md`).
- Panel search window (plan U3.15): Ctrl+K (⌘K) or the header button finds pages of the
  menu and up to 5 orders, products and customers of the organization
  (`GET /api/v1/search/`); products use the typo-tolerant search, customer names ignore
  Polish letters. Keyboard: arrows, Enter, Esc.
- Catalog cache (plan U2.8): the public product list, product pages, categories and
  store facts are kept in Valkey (`CATALOG_CACHE_SECONDS`, 300 by default). Any saved or
  deleted catalog row (also stock and the store) raises the
  organization's catalog version at once and after the commit, so changes show at once.
  Answers carry an ETag; `If-None-Match` gets `304` (`docs/guides/catalog-cache.md`).
- Product search (plan U2.9): the storefront and the panel product list tolerate typos
  (`pg_trgm` word similarity) and ignore Polish letters and case (`unaccent`); an exact
  SKU comes first, then names equal to, starting with and containing the query, then the
  most similar names. The storefront gets a "Sort by" list: best match, name, price up
  or down, newest (`sort` in the API). Migration `catalog.0009` creates the two trusted
  extensions (`docs/guides/search.md`).
- HTML emails (plan U2.15): every email has an HTML and a plain-text part. Buyer emails
  carry the store's logo, colour and name (also as the sender's name), are written in the
  store's language (Polish for `pl-*`, English otherwise) and end with the seller from the
  invoice settings. The order confirmation links to the order page. Stores → Settings →
  Emails previews the order confirmation with a sample order (light and dark). Emails to
  merchants use `APP_NAME` and `PANEL_EMAIL_LANGUAGE`. Texts live in
  `backend/apps/emails/texts.py` (`docs/guides/emails.md`).
- Two-step verification required by the organization (plan U2.14): Organization →
  Security turns the rule on (owners and admins, from a session that used a second step).
  Members who signed in with a password only see a setup page: an authenticator app, a
  security key or a passkey (Keycloak application-initiated actions), then a new sign-in
  with it. The panel API answers `403 two_factor_required`; API keys are not affected.
  The panel realm gets the sign-in flow `kramio browser` and the `amr` claim; existing
  realms run `infrastructure/keycloak/enable-two-factor.sh` once
  (`docs/guides/two-factor.md`).
- The buyer's own data (plan U2.13b): on the storefront account page a buyer downloads
  their data (JSON) and deletes the account: saved addresses in every store and the saved
  cart go at once, orders stay with the stores, and Keycloak deletes the sign-in after a
  new password check (application-initiated action `delete_account`, no admin rights).
  The buyer realm file switches the action on; existing realms need two `kcadm` commands
  (`docs/guides/buyer-accounts.md`).
- GDPR tools in the panel (plan U2.13a): owners and admins export everything the
  organization keeps about a customer (JSON) and erase the personal data: placeholders
  for the contact data, addresses deleted, order address snapshots reduced to the
  country, download details, webhook payloads and activity entries cleaned. Orders and
  invoices stay (tax law; verify the period). Customers with open orders cannot be
  erased. Organization → Privacy: erase inactive customers after N months (off by
  default); download IP and browser kept 90 days. Guide: `docs/guides/privacy.md`.
- Organization activity log (plan U2.12): every create, change and delete of the
  organization's data made in the panel or with an API key is recorded automatically,
  with the author, the changed fields (old → new; secrets masked) and the request ID.
  Organization → Activity (owners and admins) with filters; `GET /api/v1/activity/`.
  Entries are written in the same transaction as the change and kept 365 days
  (`ACTIVITY_RETENTION_DAYS`). Guide: `docs/guides/activity-log.md`.
- Outgoing webhooks (plan U2.11): owners and admins add endpoints (Organization →
  Webhooks) for order, payment, shipment and invoice events. Each request carries the
  object's current state and an HMAC-SHA256 signature (`Kramio-Signature`, secret shown
  once, rotatable). 8 attempts in about a day, then failed; an endpoint failing for 3
  days is switched off and the owners get an email. Delivery history with manual resend
  and a test event. Only public https addresses (checked on each attempt, no redirects).
  Guide: `docs/guides/webhooks.md`.
- Organization API keys (plan U2.10): owners and admins create keys for integrations
  (Organization → API keys) with a role (Manager, Sales, Warehouse, Accountant, Viewer)
  and an optional expiry date. `Authorization: Bearer kramio_...`; no CSRF, no session.
  The key is shown once and stored as a hash; revoking stops it at once; the list shows
  the last use. A key acts as a technical member, so role checks and tenant isolation
  stay the same; it never reaches members, invitations, organizations, keys, sessions,
  the storefront or webhooks. Extensions can turn keys off (`api_key_access = False`).
  Guide: `docs/guides/api-keys.md`.
- CSV import and export (plan U3.13): products (one row per variant, keyed by SKU; create
  and update; prices per currency, categories, attributes), stock (new quantities, saved
  as stock movements) and orders (with buyers' data; only for members who manage
  orders). Every import is checked first and saves all rows or none; errors show the
  row and column. Comma or semicolon (decimal comma for Excel in Polish), UTF-8 with BOM,
  Windows-1250 accepted, cells protected against CSV injection. Owners and admins see
  the import and export history. Guide: `docs/guides/csv-import-export.md`.
- Product attributes (plan U3.10): each store defines attributes (size, colour, brand)
  on the product or the variant level, with allowed values in order; product and variant
  forms use selects, and the API checks the values. Renamed values change everywhere (also
  swaps); values and attributes in use cannot be removed. Storefront filters with counts
  (`attr.<code>=<value>`, any value of one attribute, all attributes), and attribute
  buttons on the product page that pick the best-fitting available variant. Demo data:
  size, roast and colour. Guide: `docs/guides/attributes.md`.
- Error reporting to Sentry or a compatible service such as GlitchTip (plan U2.3):
  on with `SENTRY_DSN`; Django and Celery errors and `ERROR` log lines with the request
  ID, environment and release. No personal data or secrets leave the server: no cookies,
  bodies, user details, IP addresses, local variables, SQL parameters or query string
  values, and only harmless headers.
- Saved addresses and a cart on the buyer account (plan U3.9b): addresses per
  organization (at most 20, a default one, no duplicates) on the account page and at
  checkout ("Save this address in my account", a saved-address picker); the cart of a
  signed-in buyer belongs to the account, follows it to other devices and takes in the
  browser's guest cart at sign-in; after sign-out the browser never shows it.
- Buyer accounts (plan U3.9a, `backend/apps/buyers`): sign-up and sign-in in the
  storefront through a separate Keycloak realm (`kramio-buyers`, email verification,
  password reset); buyers are not Django users and never reach the panel. One sign-in for
  every store; each store shows the buyer's orders placed while signed in and, with a
  verified email, earlier guest orders. The checkout is prefilled for signed-in buyers;
  sign-out ends the Keycloak session too. Off in production until
  `BUYER_ACCOUNTS_ENABLED=1`. Guide: `docs/guides/buyer-accounts.md`.
- Shipments and shipping carriers (`backend/apps/shipping`): a carrier extension point
  (services, pickup points, shipments, labels, tracking by polling and webhooks); delivery
  methods name a carrier and a service; pickup point search at checkout (phone required);
  shipments in the panel (parcel size, label PDF, tracking events, refresh) and on the
  buyer's order page; the order moves to shipped and completed with its shipments; the
  "shipped" email lists the tracking numbers, and a "ready for pickup" email. Core carriers:
  `manual` (tracking number by hand) and a test simulator (`SHIPPING_FAKE_CARRIER`). Guide:
  `docs/guides/shipping.md`. InPost comes as a Pro module. Carriers may give the tracking
  number later in a tracking update and say when the label is ready (`label_ready`); the
  webhook address answers `GET` checks.
- VAT rates per product (empty: the store's rate). Order items keep their rate; orders keep
  a VAT breakdown per rate (`tax_breakdown`: gross, net, VAT; the discount is split over
  the rates in proportion, shipping uses the store's rate). The checkout, the order pages
  and the email show VAT per rate. Existing orders get a one-rate breakdown (migration).
  The demo e-books use 5 % as an example of a second rate. See
  `docs/guides/checkout-defaults.md`; check the assumptions with an accountant.
- Discount codes per store (`backend/apps/discounts`): percent or amount off the products,
  or free delivery; minimum order, start and end dates, a total limit and a limit per
  customer email. One code per order. The order keeps the code and the amount
  (`discount_code`, `discount_total`); totals, VAT, the payment, emails and sales
  statistics include it. Uses are orders that are not cancelled, checked under a row lock,
  so an expired unpaid order gives its use back. Panel: a Discount codes tab in the store
  settings; storefront: a code field in the checkout summary
  (`POST /api/v1/storefront/stores/{id}/checkout/discount/`, rate limited). Used codes
  cannot be deleted, only turned off. The demo has `WELCOME10` and `FREESHIP`.
- Storefront SEO: Django serves store pages with title, description, canonical URL, Open
  Graph tags and JSON-LD (`Product` with offers), so search engines and link previews see
  products without running the app; `noindex` for checkout and order pages; `robots.txt`
  and per-store `sitemap.xml` (`backend/apps/seo`, `STOREFRONT_HTML_URL`).

### Security

- Sign-out ends the Keycloak session too (RP-initiated logout); sessions last 12 hours.
- Production refuses the public development defaults (database password, OIDC secret,
  storage key, broker URL).
- Uploaded images are re-encoded without EXIF/GPS metadata.
- Invitations: rate limit and a daily cap per organization.
- Plan limits apply when archived products or suspended members are restored.
- At most 50 items per storefront order; daily purge of unused guest carts.
- The payment simulator's webhook is refused when the simulator is off and no longer
  fails on non-UTF-8 bodies; provider error details stay in the server log.
- Security headers in the development proxy; the Inter font is bundled instead of being
  loaded from Google Fonts.
- `docs/security.md`: security model, review results and known limits.
- `.github/SECURITY.md`: report vulnerabilities privately through GitHub.
- Backend image: Debian security updates at build time; no `pip` (its bundled urllib3 and
  msgpack had known vulnerabilities and are never used); no uv cache in the image; in the
  production image, code and packages are owned by root, and the app can write only
  `staticfiles/` and `media/`. The image is about 340 MB smaller.

### Changed

- The repository is public. Internal business notes and an early AI task description
  moved to the private Pro repository.
- Product name: Kramio (display names; technical identifiers keep `commerce`).
- Keycloak realm path is read from `OIDC_ISSUER`.
- The blue MUI template theme is replaced by the White and Black themes. Theme CSS
  variables use the `--kramio-` prefix (was `--template-`).

### Fixed

- The storefront showed "in stock" when the stock lay in several warehouses, but the
  order could not be confirmed; orders now split over warehouses (plan U3.6).
- The hourly expiry of unpaid storefront orders looked only at the 500 oldest open orders;
  it now checks all of them.
- Accessibility: the page title in the panel is a level-one heading; the notification
  badge no longer conflicts with the bell button's name; the duplicate image link in a
  product card is hidden from screen readers and the tab order (plan U3.20).
- Orders created in the panel store their VAT (item rates and the breakdown per rate) like
  checkout orders. Before, their VAT was 0 in invoices and reports (plan U3.18).
- Multi-line text fields grow with their content (the theme had a fixed height).
- Alerts use the colour of their severity (the template showed every alert in orange).
- The side menu keeps its theme background (two theme files defined `MuiDrawer`, and the
  later one replaced the first).
- Text fields show a red border when their value is invalid.
