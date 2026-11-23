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
just api-types   # after an API change: regenerate the OpenAPI schema and the frontend types
just seed-demo   # demo shop with products, images, orders; sign in as demo@example.com / kramio-demo
```

**Demo mode.** `DEMO_MODE=1` in `.env` turns the stack into the public demo: the demo data
and password are reset every night at 03:00 UTC, mail goes only to `example.com`
addresses, invitations accept only such addresses, and the UI shows a demo notice and the
demo credentials on the sign-in page.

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

## API

The API is documented with OpenAPI. With the stack running, open:

- Swagger UI: <http://localhost:8080/api/docs/>
- Schema (YAML/JSON): <http://localhost:8080/api/schema/>

Every endpoint declares its request and response types; CI fails when an endpoint or a
type is undocumented. In production the docs are visible to staff only, unless
`API_DOCS_PUBLIC=1`.

| Area | Base path | Auth |
|---|---|---|
| Identity and session | `/api/v1/identity/` | Keycloak OIDC, session cookie |
| Organizations, members, invitations | `/api/v1/organizations/` | session |
| Stores, checkout settings, shipping | `/api/v1/stores/` | session + selected organization |
| Products, variants, prices, images | `/api/v1/products/` | session + selected organization |
| Categories | `/api/v1/categories/` | session + selected organization |
| Warehouses and inventory | `/api/v1/inventory/` | session + selected organization |
| Customers, orders, statistics | `/api/v1/orders/` | session + selected organization |
| Public storefront, guest cart, checkout | `/api/v1/storefront/` | none (CSRF on writes) |
| Health | `/api/health/live/`, `/api/health/ready/` | none |

Open a store's public preview at `/store/{store_uuid}/`. Active stores can be previewed from the dashboard; the storefront currently provides product browsing with images and availability, a guest cart that rejects sold-out physical variants, and a guest checkout with placeholder Polish values (PLN, 23% VAT, sample shipping prices, bank transfer and a development payment simulator).

The local Keycloak OIDC login flow, core Organization/Membership/Invitation/Store/Product/Variant/Price/Category/ProductImage/Warehouse/StockItem/StockMovement/Customer/CustomerAddress/Order/Cart models, session-level organization selection, basic organization invitations and membership management, and initial organization-scoped commerce APIs are implemented. The public storefront API currently lists active products and priced variants, and returns product details for an active store. The React storefront at `/store/{store_uuid}/` supports browsing, variant selection, a guest cart, and a guest checkout with an order status page. The guest cart API uses an HttpOnly per-store cookie, stores only its SHA-256 hash, requires CSRF for mutations, and recalculates display prices from the server. Invitations expire after seven days, store only a hash of their token, and require the invited address to be verified in Keycloak. Product images are validated and stored privately in RustFS, and image reads require an authenticated active organization membership. Inventory quantities are changed through audited adjustments and cannot fall below reserved stock. Orders snapshot product names, SKUs, product types, prices, and the selected or default billing/shipping addresses at creation; confirming an order reserves physical stock from one warehouse, cancellation releases the reservation, and shipping deducts it. Digital order items do not consume warehouse stock. Customer addresses are managed in an organization-scoped address book. Payments support bank transfer (marked paid by staff) and a development-only simulator; a real payment provider and returns handling are not connected yet. Store, catalog, inventory, and order endpoints derive the organization from the server session and active membership; guest cart and catalog endpoints derive it from the selected store. Invitation emails are delivered through the transactional outbox (Mailpit locally); customers receive order confirmation and payment emails through the same outbox. Google/Microsoft federation, PostgreSQL Row-Level Security, full tenant isolation across commerce data, and production deployment configuration are not implemented yet.

## Architecture

Third-party code and licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

See [docs/implementation-status.md](docs/implementation-status.md) for completed and remaining work, [docs/extensions.md](docs/extensions.md) for tenancy and extension points, [docs/architecture.md](docs/architecture.md), [docs/spec.md](docs/spec.md), [docs/cart-checkout-design.md](docs/cart-checkout-design.md), and [docs/example_sso.md](docs/example_sso.md).
