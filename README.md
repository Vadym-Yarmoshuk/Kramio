# Multi-Tenant Commerce Platform

Modular-monolith SaaS commerce platform. The repository contains the Django/React foundation and a first local SSO flow through Keycloak. Tenant and commerce modules will be added in later phases.

## Stack

- Backend: Python 3.14, Django 6.1, Django REST Framework 3.18, dependencies managed by `uv`
- Frontend: React 19, TypeScript 7, Vite 8, Material UI 9 (built on the free MUI templates), MUI X Data Grid and Charts (MIT), React Router 8, TanStack Query, i18next with English and Polish (Node 26). See [docs/frontend.md](docs/frontend.md).
- Database: PostgreSQL 18
- Background tasks: Celery worker and Celery Beat with RabbitMQ; domain events use a transactional outbox (see [docs/events-outbox.md](docs/events-outbox.md))
- Local email: Mailpit catches all outgoing mail
- Cache infrastructure: Valkey 9 (BSD-licensed Redis fork; not yet wired into Django sessions)
- Local identity provider: Keycloak
- Reverse proxy: Nginx
- Development object storage: RustFS (S3-compatible)

## Start the development environment

Copy `.env.example` to `.env`, then start Docker Desktop and run:

```powershell
docker compose up --build
```

Open the application at <http://localhost:8080>. Django admin is at <http://localhost:8080/admin/>. Keycloak is available at <http://localhost:8081/> the RustFS console at <http://localhost:9001/> (S3 API: port 9000), and the Mailpit inbox at <http://localhost:8025/>. The credentials in `.env.example` are for local development only; replace them before any shared or deployed environment.

On first start, Django applies migrations and creates the default `Root`, `Admin`, and `User` groups. To designate the platform owner, first sign in once through the application with the intended Keycloak account. Then use that Keycloak user's ID from the Keycloak Admin Console as the OIDC subject:

```powershell
docker compose exec backend uv run --no-sync python manage.py bootstrap_root --issuer http://localhost:8081/realms/commerce-platform --subject "<keycloak-user-id>"
```

The command promotes the already linked local application user, does not create a Django password, and refuses to promote a second superuser. Sign in to the application through Keycloak before opening Django admin. Protect the owner account with Keycloak MFA and rotate local development credentials before use beyond a private workstation.

## Local Keycloak login

Keycloak imports the local `commerce-platform` realm from `infrastructure/keycloak/commerce-platform-realm.json`. Create a test user in the Keycloak Admin Console at <http://localhost:8081/> and mark its email as verified. Then open <http://localhost:8080/> and sign in. A successful first login creates a Django user, adds only the `User` group, and links the external identity by `(issuer, subject)`. If the email already belongs to another Django account, login is rejected; it is not linked automatically.

The realm JSON contains a deliberately public **local-development-only** client secret so the imported test realm can work out of the box. Do not reuse it outside local development. The local realm does not yet configure Google or Microsoft federation, and application logout currently ends the Django session only.

## Development tasks

Common tasks are in the [`justfile`](justfile). They run inside Docker, so the host needs only Docker (and Node for end-to-end tests). Install [`just`](https://just.systems) (`winget install Casey.Just`, `brew install just`, or `uv tool install rust-just`), then:

```powershell
just up          # build and start the stack
just check       # lint + type checks + tests (backend and frontend)
just test        # pytest on PostgreSQL + Vitest; extra args go to pytest, e.g. just test -k checkout
just e2e         # Playwright against the running stack (Chromium on the host)
```

| Area | Tools |
|---|---|
| Backend | Ruff (lint + format), mypy with django-stubs, pytest + pytest-django on PostgreSQL |
| Frontend | TypeScript, Oxlint (type-aware), Vitest + Testing Library, Playwright |
| CI | GitHub Actions: `.github/workflows/ci.yml` (every push and pull request), `.github/workflows/e2e.yml` (full stack, pull requests to `main`) |
| Dependencies | Dependabot, weekly grouped updates (`.github/dependabot.yml`) |

Without `just`, run the same commands directly, for example `docker compose run --rm backend uv run --no-sync pytest`.

## Local Python workflow (optional)

Install Python 3.14 and `uv`, then:

```powershell
uv sync --locked
uv run python manage.py makemigrations
uv run python manage.py migrate
uv run python manage.py sync_default_groups
uv run python manage.py runserver
```

Set `POSTGRES_HOST=localhost` and the other database variables from `.env` when running Django outside Docker. `uv.lock` pins the resolved Python dependencies.

## Current endpoints

- `GET /api/health/` - basic application health response
- `GET /api/v1/identity/auth/login/` - start Keycloak login; optional `?provider=google` or `?provider=microsoft` when that provider is configured in Keycloak
- `GET /api/v1/identity/auth/oidc/callback/` - OIDC callback
- `GET /api/v1/identity/auth/me/` - current Django user (requires a session)
- `GET /api/v1/identity/auth/organizations/` - organizations with an active membership for the signed-in user
- `POST /api/v1/identity/auth/organizations/select/` - select an organization for the current session; the backend rechecks active membership
- `GET /api/v1/organizations/` - list organizations where the current user has an active membership
- `POST /api/v1/organizations/` - create an active organization and assign the creator the `OWNER` membership role
- `GET /api/v1/organizations/{organization_id}/members/` - list active and suspended members (owner/admin only)
- `PATCH /api/v1/organizations/{organization_id}/members/{membership_id}/` - change a member role or suspend/restore access; only the owner can manage administrator roles
- `GET /api/v1/organizations/{organization_id}/invitations/` - list pending invitations (owner/admin only)
- `POST /api/v1/organizations/{organization_id}/invitations/` - invite an email with a tenant role; emails a one-time link through the outbox and also returns the link as a manual fallback
- `POST /api/v1/organizations/invitations/accept/` - accept a valid invitation after signing in with the matching verified email
- `GET /api/v1/stores/` - list stores in the server-selected active organization
- `POST /api/v1/stores/` - create a store in the server-selected active organization (owner/admin/manager)
- `GET /api/v1/stores/{store_id}/` - get store details, scoped to the selected organization
- `PATCH /api/v1/stores/{store_id}/` - update store settings, scoped to the selected organization (owner/admin/manager)
- `GET /api/v1/products/?store_id={store_id}` - list products in a store belonging to the selected organization; supports `search`, `page`, and `page_size`
- `POST /api/v1/products/` - create a draft physical or digital product in a store belonging to the selected organization (owner/admin/manager)
- `GET /api/v1/products/{product_id}/` - get product details, scoped to the selected organization
- `PATCH /api/v1/products/{product_id}/` - update product fields, scoped to the selected organization (owner/admin/manager)
- `DELETE /api/v1/products/{product_id}/` - archive a product without deleting its record
- `GET/POST /api/v1/products/{product_id}/variants/` - list or create organization-scoped SKUs and JSON attributes
- `PATCH/DELETE /api/v1/products/variants/{variant_id}/` - update or archive a SKU
- `GET/POST /api/v1/products/variants/{variant_id}/prices/` - list or add a variant price per currency
- `PATCH /api/v1/products/variants/{variant_id}/prices/{price_id}/` - update a price without using floating-point amounts
- `GET/POST /api/v1/products/{product_id}/images/` - list or upload private product images (PNG, JPEG, WebP; 10 MB max)
- `GET /api/v1/products/images/{image_id}/content/` - stream an image after checking the signed-in user's active organization membership
- `PATCH/DELETE /api/v1/products/images/{image_id}/` - update image alt text/order or remove it from RustFS
- `GET /api/v1/categories/?store_id={store_id}` - list active categories for a store in the selected organization
- `POST /api/v1/categories/` - create a category in a store, optionally under a parent category
- `GET/PATCH/DELETE /api/v1/categories/{category_id}/` - get, update, or archive an organization-scoped category
- `GET/POST /api/v1/warehouses/` - list organization warehouses or create one (owner/admin/manager)
- `GET /api/v1/inventory/items/` - list organization stock by warehouse and product SKU
- `GET /api/v1/inventory/movements/` - list the latest 100 organization-scoped stock adjustments
- `GET/POST /api/v1/orders/customers/` - list or add customers in the active organization (email is normalized)
- `GET/PATCH /api/v1/orders/customers/{customer_id}/` - retrieve or update an organization-scoped customer profile
- `GET/POST /api/v1/orders/customers/{customer_id}/addresses/` - list or add billing/shipping addresses for a customer
- `GET/PATCH/DELETE /api/v1/orders/customers/{customer_id}/addresses/{address_id}/` - view, update or delete an address
- `GET/POST /api/v1/orders/` - list orders (paginated: `page`, `page_size`; filters: `store_id`, `status`, `payment_status`, `source`, `customer_id`, `search` by number, email or name) or create a draft order with a customer and priced variant lines
- `GET/PATCH /api/v1/orders/{order_id}/` - read an order or advance it through allowed lifecycle transitions; confirmation reserves a single warehouse's available stock, cancellation releases it, shipping deducts it
- `GET /api/v1/orders/stats/?store_id=&days=` - dashboard statistics: revenue, orders, average order value, comparison with the previous period, daily series, top products
- `GET /api/v1/inventory/variants/` - active variants of draft or active products for stock pickers (`store_id`, `search`)
- `GET /api/v1/storefront/stores/{store_uuid}/` - public name, currency and locale of an active store
- `GET /api/v1/storefront/stores/{store_uuid}/products/` - list active public products and priced variants with image URLs and an `available` flag (no stock counts; 20 per page by default, maximum 100)
- `GET /api/v1/storefront/stores/{store_uuid}/images/{image_id}/` - stream a public image of an active product in that store (the bucket stays private; short public cache with ETag)
- `GET /api/v1/storefront/stores/{store_uuid}/products/{product_slug}/` - get an active product in the selected public store
- `GET/DELETE /api/v1/storefront/stores/{store_uuid}/cart/` - read or empty a guest cart; GET creates an anonymous cart when needed
- `POST /api/v1/storefront/stores/{store_uuid}/cart/items/` - add a priced active variant; quantities merge, prices are always read from the server, and sold-out physical variants return 409
- `PATCH/DELETE /api/v1/storefront/stores/{store_uuid}/cart/items/{item_id}/` - update or remove an item owned by the guest cart cookie
- `GET /api/v1/storefront/stores/{store_uuid}/checkout/options/` - shipping methods with cost for the current cart, payment methods and VAT (placeholder values, see `backend/apps/checkout/config.py`)
- `POST /api/v1/storefront/stores/{store_uuid}/checkout/` - place a guest order from the cart; requires CSRF and an `Idempotency-Key` UUID header; returns the order and an access token
- `GET /api/v1/storefront/stores/{store_uuid}/orders/{order_id}/` - guest order status (requires the `X-Order-Token` header)
- `POST /api/v1/storefront/stores/{store_uuid}/orders/{order_id}/simulate-payment/` - development-only payment simulator (`CHECKOUT_FAKE_PAYMENTS`)
- `GET/PATCH /api/v1/stores/{store_id}/checkout-settings/` - per-store VAT rate, delivery countries, bank transfer details, terms and withdrawal period (seeded from `backend/apps/checkout/config.py`)
- `GET/POST /api/v1/stores/{store_id}/shipping-methods/`, `PATCH/DELETE .../{method_id}/` - per-store delivery methods priced in the store currency
- `POST/DELETE /api/v1/stores/{store_id}/logo/` - upload (PNG, JPEG, WebP) or remove the storefront logo; `PATCH /api/v1/stores/{store_id}/` also accepts `tagline` and `primary_color`
- `GET /api/v1/storefront/stores/{store_uuid}/logo/` - public store logo (long cache, versioned URL)
- `POST /api/v1/orders/{order_id}/mark-paid/` - record a received bank transfer (owner/admin/manager/accountant)
- `POST /api/v1/inventory/adjustments/` - adjust a variant's quantity with a required reason (owner/admin/manager/warehouse); records a stock movement for audit
- `GET /api/v1/identity/auth/csrf/` and `POST /api/v1/identity/auth/logout/` - CSRF token and local session logout
- `/admin/` - Django administration

Open a store's public preview at `/store/{store_uuid}/`. Active stores can be previewed from the dashboard; the storefront currently provides product browsing with images and availability, a guest cart that rejects sold-out physical variants, and a guest checkout with placeholder Polish values (PLN, 23% VAT, sample shipping prices, bank transfer and a development payment simulator).

The local Keycloak OIDC login flow, core Organization/Membership/Invitation/Store/Product/Variant/Price/Category/ProductImage/Warehouse/StockItem/StockMovement/Customer/CustomerAddress/Order/Cart models, session-level organization selection, basic organization invitations and membership management, and initial organization-scoped commerce APIs are implemented. The public storefront API currently lists active products and priced variants, and returns product details for an active store. The React storefront at `/store/{store_uuid}/` supports browsing, variant selection, a guest cart, and a guest checkout with an order status page. The guest cart API uses an HttpOnly per-store cookie, stores only its SHA-256 hash, requires CSRF for mutations, and recalculates display prices from the server. Invitations expire after seven days, store only a hash of their token, and require the invited address to be verified in Keycloak. Product images are validated and stored privately in RustFS, and image reads require an authenticated active organization membership. Inventory quantities are changed through audited adjustments and cannot fall below reserved stock. Orders snapshot product names, SKUs, product types, prices, and the selected or default billing/shipping addresses at creation; confirming an order reserves physical stock from one warehouse, cancellation releases the reservation, and shipping deducts it. Digital order items do not consume warehouse stock. Customer addresses are managed in an organization-scoped address book. Payments support bank transfer (marked paid by staff) and a development-only simulator; a real payment provider and returns handling are not connected yet. Store, catalog, inventory, and order endpoints derive the organization from the server session and active membership; guest cart and catalog endpoints derive it from the selected store. Invitation emails are delivered through the transactional outbox (Mailpit locally); customers receive order confirmation and payment emails through the same outbox. Google/Microsoft federation, PostgreSQL Row-Level Security, full tenant isolation across commerce data, and production deployment configuration are not implemented yet.

## Architecture

Third-party code and licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

See [docs/implementation-status.md](docs/implementation-status.md) for completed and remaining work, [docs/extensions.md](docs/extensions.md) for tenancy and extension points, [docs/architecture.md](docs/architecture.md), [docs/spec.md](docs/spec.md), [docs/cart-checkout-design.md](docs/cart-checkout-design.md), and [docs/example_sso.md](docs/example_sso.md).
