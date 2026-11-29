# Architecture: Kramio

## Product shape

A hosted SaaS where organizations (tenants) manage their commerce operations, users, products, orders, and settings. The platform operator manages plans, billing, tenant lifecycle, and support access. Keep the first release a modular monolith: one Django deployment and one PostgreSQL database, with clear module ownership. Celery workers handle asynchronous work through RabbitMQ.

## Runtime layout

```text
Browser -> Nginx (dev) / Caddy (Pro production)
             |-> React app: merchant panel (panel host)
             |-> React app: storefront (own host, no panel code)
             |-> Django REST API ---> PostgreSQL (source of truth)
             |        |          ---> RustFS / S3 (private files: images, digital products)
             |        |          ---> Valkey (cache, rate limits)
             |        +-- outbox --> RabbitMQ --> Celery worker (email, deliveries, handlers)
             |                                    Celery Beat (dispatch, expiry, demo reset)
             +-> Keycloak (OIDC; Django is the client, tokens stay on the server)
```

PostgreSQL is the source of truth. RabbitMQ transports tasks; domain events are first
written to the outbox table in the same transaction as the change.

## Backend framework decision

**Decision: keep Django (6.1) with Django REST Framework as the backend for the modular monolith.** This product needs relational domain models, migrations, permissions, sessions, and an operator admin interface; replacing Django with FastAPI would mean assembling and maintaining equivalents for much of that foundation. FastAPI is a reasonable choice for a future standalone API service when measured async or throughput requirements justify a separate service, but it is not a reason to split the initial product.

## Django modules

Core modules (`backend/apps/`):

- `accounts`: custom `User` model, platform groups (Root, Admin, User), platform operator permission, root bootstrap command.
- `identity`: Keycloak OIDC client (BFF), identity links `(issuer, subject)`, sessions.
- `organizations`: organizations (the tenant), memberships, roles, invitations.
- `tenancy`: tenant context, DRF permissions, role capabilities, `for_tenant()` querysets, plan-limit hook.
- `stores`: stores, branding.
- `catalog`: products, variants, prices, categories, images, warehouses, inventory.
- `carts`: guest carts and the public catalog (search, categories).
- `checkout`: guest checkout, per-store checkout settings, shipping methods.
- `orders`: customers, addresses, orders, status history, dashboard statistics.
- `payments`: payment provider interface and registry, webhooks, refunds, expiry.
- `digital`: digital files, deliveries, signed downloads, download history.
- `events`: transactional outbox, handler registry, idempotent delivery.
- `security`, `observability`: rate limiting, storefront CSRF, request IDs, JSON logs, health checks.
- `demo`: demo data (`seed_demo`), demo mode, nightly reset.
- `extensions`: extension points for modules outside the Core. See [extensions.md](extensions.md).

Pro modules (private repository): `kramio_pro.stripe_payments` (Stripe adapter),
`kramio_pro.billing` (SaaS plans, Stripe Billing, platform operator panel and audit log),
the `billing` frontend module and the production stack (`deploy/`).

### Open core boundary

The Core (public, MIT) must not import Pro code. Pro modules (private, commercial license) are separate Django apps and frontend modules. They connect through extension points defined in the Core: extra installed apps and URLs, the payment adapter registry, outbox event consumers, limit-check hooks, and a frontend module registry (routes, sidebar items, settings tabs, translations). The Core runs and passes its tests without any Pro module.

Modules own their models and expose service functions/events rather than importing each other's internals. Keep HTTP views thin; put business rules in application services and transaction boundaries.

## Tenant isolation

The organization is the tenant. Begin with a shared PostgreSQL schema and a non-null `organization_id` on every tenant-owned record. Resolve the active tenant from a verified membership and an explicit tenant context (subdomain or selected organization); never trust a client-supplied tenant ID by itself. Scope all tenant queries and writes through shared queryset/service helpers. Add database constraints that include `organization_id` for tenant-local uniqueness. Platform operator access must use separate permissions and be audited. Add tests for cross-tenant read and write denial before shipping.

## SSO and authentication

For the initial release, the platform is an OIDC client and Keycloak is the authoritative identity provider for user accounts, credentials, MFA, and external federation. Django keeps a local application `User` record as the stable principal for domain relationships, audit records, and Django sessions. Link that record to Keycloak using the validated `(issuer, subject)` pair; do not duplicate or authenticate the Keycloak password in Django.

Use OIDC Authorization Code Flow with PKCE, secure server-side sessions, strict redirect URI allowlists, state/nonce validation, and verified-email provisioning. Keep platform-wide Django permissions separate from tenant authorization. Tenant membership and tenant roles belong to Django `Membership`; Keycloak groups and role claims must not grant tenant access automatically. Customer-facing OIDC issuance is a separate future product capability, not part of this login integration.

Do not build an OAuth/OIDC protocol implementation from scratch. Use a maintained Django OIDC client library and keep identity authentication separate from tenant membership and commerce authorization.

## Event and task handling

Use Celery for slow or retryable work such as email, exports, webhook delivery, and payment reconciliation. Commit domain changes before publishing work. For reliable event delivery, add a transactional outbox table and a dispatcher; consumers should be idempotent and tasks should have bounded retries and dead-letter/alert handling. Do not treat a Celery task as the only record of a business event.

## API and frontend

Version the API under `/api/v1/`. Use explicit serializers and tenant-aware permission classes. The React app should keep access tokens out of local storage; prefer secure, HttpOnly, SameSite cookies when frontend and API deployment allow it. Use Material UI theme tokens and generated/typed API clients where practical.

## Deployment baseline

Docker Compose for development: `nginx`, `web`, `worker`, `beat` (only if scheduled tasks are needed), `postgres`, and `rabbitmq`. Use separate production images/processes, health checks, non-root containers, secrets from the deployment environment, TLS at the edge, database backups, and structured logs. Never expose PostgreSQL or RabbitMQ management ports publicly.

## Decisions taken

- Commerce domain: physical and digital goods; SaaS subscriptions for merchants (Pro).
- Tenant URL model: the panel works on the selected organization (session); storefronts
  are addressed by store UUID. Custom domains per store are v2.
- Payment provider for Pro: Stripe. Default market: Poland (PLN, 23 % VAT), configurable
  per store.
- Buyer accounts use a separate Keycloak realm (`kramio-buyers`) and the storefront
  session; buyers are not Django users and never reach the panel. Guests can still check
  out. See [guides/buyer-accounts.md](guides/buyer-accounts.md).

Progress and the plan: [implementation-status.md](implementation-status.md) (Polish).
