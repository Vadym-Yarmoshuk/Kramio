# Architecture: Multi-Tenant Commerce Platform

## Product shape

A hosted SaaS where organizations (tenants) manage their commerce operations, users, products, orders, and settings. The platform operator manages plans, billing, tenant lifecycle, and support access. Keep the first release a modular monolith: one Django deployment and one PostgreSQL database, with clear module ownership. Celery workers handle asynchronous work through RabbitMQ.

## Runtime layout

```text
Browser -> Nginx -> React application / Django REST API
                              |             |
                              |             +-> PostgreSQL
                              |             +-> RabbitMQ -> Celery workers
                              +-> OIDC login redirects
```

Use PostgreSQL as the source of truth. RabbitMQ transports tasks/events; it is not a database. Start with Django's database-backed task results only if task result tracking is needed. Add Valkey (the Redis-compatible cache in Compose) only when a concrete cache, rate-limit, or ephemeral-state need exists.

## Backend framework decision

**Decision: keep Django (6.1) with Django REST Framework as the backend for the modular monolith.** This product needs relational domain models, migrations, permissions, sessions, and an operator admin interface; replacing Django with FastAPI would mean assembling and maintaining equivalents for much of that foundation. FastAPI is a reasonable choice for a future standalone API service when measured async or throughput requirements justify a separate service, but it is not a reason to split the initial product.

## Django modules

Modules in the code today (`backend/apps/`):

- `accounts`: custom Django `User` model, default platform groups, root bootstrap command.
- `identity`: Keycloak identity mappings, OIDC client integration, and Django application sessions. Keycloak owns login credentials, MFA, and identity-provider federation.
- `organizations`: organizations (the tenant), membership, roles, invitations.
- `stores`: stores, store settings, branding.
- `catalog`: products, variants, prices, categories, images, warehouses, and inventory.
- `carts`: guest carts.
- `checkout`: guest checkout, per-store checkout settings, shipping methods, payment state.
- `orders`: customers, addresses, orders, status history, dashboard statistics.
- `events`: transactional outbox, event registry, and idempotent consumers. Email notifications are delivered through it.
- `tenancy`: tenant context from the session, DRF permission classes, role capabilities, scoped querysets (`for_tenant()`), and the plan-limit hook. Every panel view uses it.
- `extensions`: extension points for modules outside the Core (`KRAMIO_EXTENSIONS`, `ExtensionConfig`). See [extensions.md](extensions.md).

Planned modules (see [implementation-status.md](implementation-status.md)):

- `payments` (Core): payment provider interface, adapter registry, bank transfer and fake adapters (v1.0, step 4). Real provider adapters are Pro.
- `subscriptions` (Pro): SaaS plans, entitlements, usage limits, and billing integration (v1.0, step 6).
- `platform_admin` (Pro): operator-only organization and platform administration with an audit trail (v1.0, step 6).
- `audit`: security and business audit trail.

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

## Delivery phases

1. Scaffold the Django modular monolith and local Compose; use Keycloak as the OIDC identity provider.
2. Implement local application-user provisioning/mapping, tenant membership, invitations, and audited platform administration.
3. Complete OIDC login and tenant-scoped API permissions, then verify tenant isolation.
4. Add catalog and order flows, then payment provider integration.
5. Add SaaS plans, entitlements, subscription billing, webhooks, and operational observability.

## Decisions to settle before implementation

- Whether customer-facing OIDC token issuance is a later product requirement; it is not part of initial platform login.
- Initial commerce domain: physical goods, digital goods, or subscription commerce.
- Tenant URL model: subdomains, custom domains, or both.
- Initial payment provider and launch jurisdictions.
