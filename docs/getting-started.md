# Getting started

This guide is for developers who run Kramio on their own machine.

## Requirements

- Docker Desktop (or Docker Engine with the Compose plugin)
- [`just`](https://just.systems): `winget install Casey.Just`, `brew install just` or
  `uv tool install rust-just`
- Node 26, only for the Playwright end-to-end tests on the host

## Start the stack

```bash
cp .env.example .env
just up
```

| Service | URL |
|---|---|
| Application (panel and storefront) | <http://localhost:8080> |
| API docs (Swagger UI) | <http://localhost:8080/api/docs/> |
| Keycloak | <http://localhost:8081/> (admin / `KEYCLOAK_ADMIN_PASSWORD`) |
| Mailpit (all outgoing mail) | <http://localhost:8025/> |
| RustFS console (S3 storage) | <http://localhost:9001/> |
| Django admin | <http://localhost:8080/admin/> |

The credentials in `.env.example` are for local development only. Replace them before any
shared or deployed environment.

## Demo data

```bash
just seed-demo
```

Creates a coffee roastery with products, images, stock, customers and 45 orders, and the
Keycloak account `demo@example.com` / `kramio-demo`. Running it again replaces the demo
data. `just seed-demo --owner you@example.com` gives the demo organization to your own
account instead (sign in once first).

## Accounts

Keycloak imports the local `commerce-platform` realm from
`infrastructure/keycloak/commerce-platform-realm.json`. Create a user in the Keycloak
admin console and mark its email as verified, or use the demo account. The first sign-in
creates a Django user in the `User` group and links it by `(issuer, subject)`. A sign-in
whose email already belongs to another Django account is rejected, not linked.

The realm file contains a deliberately public **local-development-only** client secret.
Never reuse it outside local development.

### Platform owner

Sign in once with the intended account, copy its user ID from the Keycloak admin
console, then:

```bash
docker compose exec backend uv run --no-sync python manage.py bootstrap_root \
  --issuer http://localhost:8081/realms/commerce-platform --subject "<keycloak-user-id>"
```

The command promotes the linked user to Root (platform operator), sets no Django password
and refuses to create a second superuser. Members of the Django group `Admin` are platform
operators too.

## Tasks

```bash
just up          # build and start the stack
just check       # Ruff, Oxlint, i18n, mypy, OpenAPI validation, tsc, pytest, Vitest
just test        # pytest on PostgreSQL + Vitest; extra args go to pytest (just test -k checkout)
just e2e         # Playwright against the running stack
just api-types   # after an API change: OpenAPI schema and the generated TypeScript client
just seed-demo   # demo shop and account
just storybook   # component catalogue with both themes: http://localhost:6006
just makemigrations / just migrations-check / just shell
```

Without `just`: `docker compose run --rm backend uv run --no-sync pytest`.

| Area | Tools |
|---|---|
| Backend | Ruff (lint and format), mypy with django-stubs, pytest + pytest-django on PostgreSQL |
| Frontend | TypeScript, Oxlint (type-aware), Vitest + Testing Library, Playwright |
| CI | GitHub Actions: `ci.yml` (every push and pull request), `e2e.yml` (full stack, pull requests to `main`) |
| Dependencies | Dependabot, weekly grouped updates |

## Demo mode

`DEMO_MODE=1` in `.env` turns the stack into a public demo: the demo data and password are
reset every night at 03:00 UTC, mail goes only to `example.com` addresses, invitations
accept only such addresses, and the UI shows a demo notice and the demo credentials.

## API

Every endpoint declares its request and response types in the OpenAPI schema, and CI fails
when one is missing. In production the docs are visible to staff only, unless
`API_DOCS_PUBLIC=1`.

| Area | Base path | Authentication |
|---|---|---|
| Identity and session | `/api/v1/identity/` | Keycloak OIDC, session cookie |
| Organizations, members, invitations | `/api/v1/organizations/` | session |
| Stores, checkout settings, shipping | `/api/v1/stores/` | session + selected organization |
| Products, variants, prices, images, digital files | `/api/v1/products/` | session + selected organization |
| Categories | `/api/v1/categories/` | session + selected organization |
| Warehouses and inventory | `/api/v1/warehouses/`, `/api/v1/inventory/` | session + selected organization |
| Customers, orders, refunds, deliveries, statistics | `/api/v1/orders/` | session + selected organization |
| Payment provider webhooks | `/api/v1/payments/webhooks/<provider>/` | provider signature |
| Storefront, guest cart, checkout, downloads | `/api/v1/storefront/` | none (CSRF on writes) |
| Health | `/api/health/live/`, `/api/health/ready/` | none |

The panel runs on http://localhost:8080 and the storefront on http://shop.localhost:8080
(two apps, see [frontend.md](frontend.md)). A store's public page is
`http://shop.localhost:8080/store/<store-uuid>/`; the panel links to it. Browsers open
`shop.localhost` without any setup; for curl or Node, add `127.0.0.1 shop.localhost` to the
hosts file or send a `Host` header.

## Python outside Docker (optional)

```bash
uv sync --locked
uv run python manage.py migrate
uv run python manage.py sync_default_groups
uv run python manage.py runserver
```

Set `POSTGRES_HOST=localhost` and the other database variables from `.env`.
