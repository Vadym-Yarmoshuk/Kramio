# Kramio

**A multi-tenant SaaS commerce template: Django + DRF, React + Material UI, Keycloak,
Celery/RabbitMQ, PostgreSQL.** Start a platform where many merchants run their own
online stores: merchant panel, storefront, checkout, payments, digital delivery and an
online demo setup, with tests and CI. Open core: this repository is MIT; optional
[Pro modules](#community-and-pro) add Stripe, SaaS subscriptions and the production stack.

[Polska wersja](README.pl.md) · [Getting started](docs/getting-started.md) ·
[Architecture](docs/architecture.md) · [Extending](docs/extensions.md) ·
[Guides](docs/README.md)

![Merchant panel: sales overview](docs/images/panel-overview.png)

| Orders | Order with refunds and digital delivery |
|---|---|
| ![Orders list](docs/images/panel-orders.png) | ![Order detail](docs/images/panel-order.png) |
| **Storefront with search and categories** | **Product editor** |
| ![Storefront](docs/images/storefront.png) | ![Product editor](docs/images/panel-product.png) |

Screenshots show the demo data from `just seed-demo` (with the Pro module installed, so
the panel also lists **Billing**).

## Features

- **Multi-tenancy**: organizations with roles (Owner, Admin, Manager, Sales, Warehouse,
  Accountant, Viewer), invitations, many stores per organization. The server selects the
  tenant; every panel endpoint is covered by an automated isolation test.
- **Catalog and inventory**: products (physical and digital), variants, prices,
  categories, images in private S3 storage with WebP renditions made in the background,
  warehouses, audited stock movements, reservations, CSV import and export of products,
  stock and orders.
- **Integrations**: organization API keys with a role, shown once and stored as a hash;
  signed outgoing webhooks with retries and delivery history; an activity log of every
  change made in the panel; GDPR export and erasure of customer data with retention
  settings.
- **Storefront and checkout**: guest cart, search and category filter, 3-step checkout
  with VAT, product attribute filters and variant pickers, buyer accounts with order history (separate Keycloak realm), shipping methods, pickup points and shipment tracking (carrier extension point), discount codes, PDF invoices, bank transfer, idempotent order placement, order status
  page, emails. Its own app and host; product pages carry Open Graph and JSON-LD for
  search engines and link previews, with `robots.txt` and sitemaps.
- **Payments**: provider interface with signed, de-duplicated webhooks, full and partial
  refunds, retry and expiry of unpaid orders. Bank transfer and a test simulator in the
  Core; Stripe in Pro.
- **Digital delivery**: versioned files, delivery after payment, short-lived signed
  download links, download limits and history, revocation on refund.
- **Merchant panel**: dashboard with charts, orders, customers, products, inventory,
  store settings and branding; English and Polish.
- **White and Black themes**: one theme folder holds every colour; pages use roles and
  themed parts, a check in CI keeps it that way, and tests check WCAG contrast. See
  [theming](docs/guides/theming.md).
- **Online demo**: seeded demo shop, nightly reset, mail and invitations limited to
  example addresses.
- **Quality**: pytest on PostgreSQL, mypy, Ruff, Vitest, Oxlint, Playwright end-to-end
  tests, OpenAPI schema checked in CI, generated TypeScript API client, Dependabot.

## Architecture

```mermaid
flowchart LR
    browser([Browser]) --> proxy[Nginx / Caddy]
    proxy --> panel[React app<br/>merchant panel]
    proxy --> shop[React app<br/>storefront, own host]
    proxy --> api[Django + DRF<br/>modular monolith]
    proxy --> kc[Keycloak<br/>OIDC]
    api -- BFF: code flow + PKCE --> kc
    api --> pg[(PostgreSQL)]
    api --> s3[(RustFS / S3<br/>private files)]
    api --> valkey[(Valkey<br/>cache, rate limits)]
    api -- outbox --> rabbit[[RabbitMQ]]
    rabbit --> worker[Celery worker]
    beat[Celery Beat] --> rabbit
    worker --> mail[SMTP]
    worker --> pg
```

The backend is one Django project split into apps (`tenancy`, `catalog`, `orders`,
`checkout`, `payments`, `digital`, …). Modules such as Pro plug in through documented
extension points; the Core never imports them. Details: [docs/architecture.md](docs/architecture.md).

## Key engineering decisions

| Decision | Why | Where |
|---|---|---|
| **Transactional outbox** for domain events | An event exists only if its business change commits; RabbitMQ outages lose nothing; handlers run once per event | [docs/events-outbox.md](docs/events-outbox.md) |
| **Idempotency everywhere money moves** | Checkout `Idempotency-Key`, one row per provider webhook event, unique delivery per order line, two-phase refunds | `checkout`, `payments`, `digital` |
| **Row locks for concurrency** | Stock reservations, refunds and download counters are checked under `SELECT … FOR UPDATE`, so parallel requests cannot oversell or over-refund | `orders.services`, `payments.services`, `digital.services` |
| **BFF authentication** | Keycloak tokens never reach the browser: Django does the OIDC code flow with PKCE and keeps an HttpOnly session; CSRF on every write | `identity` |
| **Server-side tenant selection** | The client never sends a tenant ID; every query goes through `for_tenant()`; a test calls every endpoint with another tenant's IDs | `tenancy`, [docs/extensions.md](docs/extensions.md) |
| **Open core through extension points** | Pro adds payment providers, plan limits, capabilities, API routes and UI pages without changing Core files | `extensions`, `src/modules` |
| **Security guards are tested by mutation** | Each guard (tenant scope, CSRF, amount check, limits) was removed once to prove a test fails | test suites |

## Quick start

Requirements: Docker Desktop, [`just`](https://just.systems) and Node 26 (for end-to-end tests).

```bash
cp .env.example .env
just up          # panel: http://localhost:8080, storefront: http://shop.localhost:8080
just seed-demo   # demo shop; sign in as demo@example.com / kramio-demo
just check       # lint, type checks and tests
just storybook   # component catalogue (White and Black themes): http://localhost:6006
```

Full setup, Keycloak accounts, the platform owner and all tasks:
[docs/getting-started.md](docs/getting-started.md).

## Community and Pro

| | Community (this repository) | Pro |
|---|---|---|
| License | MIT, free | Commercial: one project, or unlimited projects |
| Multi-tenant panel, storefront, checkout, digital delivery | ✓ | ✓ |
| Payment provider interface, bank transfer, test simulator | ✓ | ✓ |
| Stripe (cards, BLIK, Przelewy24), webhooks, refunds | | ✓ |
| SaaS plans and limits, Stripe Billing subscriptions | | ✓ |
| Platform operator panel (suspension, limit overrides, audit log) | | ✓ |
| Production stack: Caddy TLS, Keycloak production mode, backups | | ✓ |
| Updates and support | Community | 12 months of updates |

Pro is not on sale yet. **Enterprise** (custom work, support contracts): contact
[the author on GitHub](https://github.com/Vadym-Yarmoshuk).

## Documentation

- [Getting started](docs/getting-started.md): local setup, accounts, tasks, API
- [Architecture](docs/architecture.md) and [events and outbox](docs/events-outbox.md)
- [Extending Kramio](docs/extensions.md): tenancy helpers, modules, payment providers
- [Guides](docs/README.md): rebranding, checkout defaults, deployment
- [Storybook](docs/frontend.md#storybook): components and theme roles in both themes
- [Security](docs/security.md): security model, review results, known limits
- [Project status and plan](docs/implementation-status.md) (Polish)
- [Changelog](CHANGELOG.md)

## License

MIT, see [LICENSE](LICENSE). Third-party code and dependency licenses:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). "Django" is a registered trademark of the
Django Software Foundation; Kramio is not affiliated with it.
