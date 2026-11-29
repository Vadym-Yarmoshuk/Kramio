# COMMERCE PLATFORM
## Technical Specification v1.0

**Project type:** Multi-Tenant SaaS E-commerce Platform  
**Architecture:** Modular Monolith  
**Deployment:** Docker Compose  
**Status:** Architecture approved – implementation in progress (see [implementation-status.md](implementation-status.md))

> **How to read this spec.** This is the target design, not a description of the current code. Where an item differs from the implementation, it is marked with one of these statuses:
>
> | Mark | Meaning |
> |---|---|
> | **Done** | Implemented in the current code. |
> | **v1.0** | Planned for the v1.0 template release. The step number refers to the "Plan wydania v1.0" in [implementation-status.md](implementation-status.md). |
> | **v2** | Deferred to the v2 roadmap. |
> | **Dropped** | Not planned. The reason is given next to the item. |
>
> Unmarked sections describe principles that apply to all work.
>
> **Distribution (decided 2026-11-20): open core.** The Core is public under the MIT license. **Pro** modules are private under a commercial license: real payment provider adapters, SaaS subscriptions and billing, the platform operator panel, and the production pack (production Compose file, database backup, monitoring). The Core must run and pass its tests without Pro. Pro connects only through documented extension points. Items below marked **Pro** belong to the Pro part. Offer tiers at launch: **Community** (free, Core only) and **Pro** (Core + Pro modules, two license variants: single project / unlimited projects). Enterprise is a contact option only. See [implementation-status.md](implementation-status.md).

---

# 1. PROJECT OVERVIEW

## 1.1 Purpose

Commerce Platform is a multi-tenant SaaS platform that allows independent businesses to create and manage online stores.

Each organization can:
- Create one or more online stores.
- Manage physical and digital products.
- Manage categories, variants and prices.
- Manage inventory and warehouses.
- Manage customers.
- Process orders and payments.
- Configure shipping and digital delivery.
- Manage employees and permissions.
- View business reports.

The platform operator can:
- Manage organizations.
- Manage SaaS subscriptions.
- Define subscription plans.
- Monitor system activity.
- Manage platform-level configuration.

## 1.2 Core principles

1. Strict tenant isolation.
2. Modular monolith architecture.
3. API-first development.
4. Domain-driven module boundaries.
5. Event-driven asynchronous processing.
6. Secure authentication and authorization.
7. Automated testing.
8. Docker-based deployment.
9. Future horizontal scalability.
10. No premature microservices.

# 2. TECHNOLOGY STACK

## 2.1 Backend

| Technology | Purpose | Status |
|---|---|---|
| Python 3.14 | Runtime | Done |
| Django 6.1 | Backend framework | Done |
| Django REST Framework | REST API | Done |
| PostgreSQL 18 | Main database | Done |
| Celery | Background processing | Done |
| RabbitMQ | Message broker | Done |
| Valkey (Redis-compatible) | Cache, rate limiting | Done (Django cache and rate limits) |
| drf-spectacular | OpenAPI documentation | Done (`/api/schema/`, `/api/docs/`, validated in CI) |
| pytest | Testing | Done (pytest-django on PostgreSQL) |
| Ruff | Linting | Done |
| mypy | Static type checking | Done (django-stubs, lenient mode for now) |

Pin exact dependency versions in the lockfile. Review framework compatibility before upgrading.

## 2.2 Frontend

| Technology | Purpose | Status |
|---|---|---|
| React 19 | UI | Done |
| TypeScript | Static typing | Done |
| Vite | Development and build | Done |
| React Router | Routing | Done |
| TanStack Query | Server state | Done |
| Zustand | Local UI state | Dropped. React context and TanStack Query cover the current needs. |
| React Hook Form | Forms | Dropped for v1.0. Forms use controlled MUI components. Reconsider if forms grow. |
| Zod | Validation | Dropped for v1.0. The backend is the source of validation rules. Reconsider together with React Hook Form. |
| Material UI (MUI) | UI components and styling system | Done (built on the free MUI templates) |
| Orval | API client generation | Done (`frontend/src/api/generated`, checked for drift in CI) |
| Oxlint | Linting | Done. Replaces ESLint: typescript-eslint does not support TypeScript 7 yet. |
| Vitest | Unit tests | Done |
| Playwright | E2E tests | Done (`frontend/e2e`, full Compose stack) |

## 2.3 Infrastructure

| Technology | Purpose | Status |
|---|---|---|
| Docker Compose | Container orchestration | Done (development). Production file: v1.0 (step 7) |
| Nginx | Reverse proxy | Done |
| Keycloak | External identity provider for the platform's initial authentication | Done |
| PostgreSQL | Persistence | Done |
| RabbitMQ | Messaging | Done |
| Valkey (Redis-compatible) | Caching | Runs, not used yet. v1.0 (step 3) |
| RustFS | S3-compatible development object storage | Done |
| Mailpit | Local email capture | Done |
| OpenTelemetry | Observability | v2. v1.0 uses JSON logs with request IDs (step 3). |

# 3. SYSTEM MODULES

## 3.1 Identity

Responsibilities:
- Application user profiles.
- OIDC integration with Keycloak for the initial platform login.
- OIDC identity mapping.
- User activation and deactivation.
- Account linking.
- Session management.

Important distinction:
For the initial release, Keycloak is the authoritative identity provider and account store for login identities, credentials, MFA, and federation to providers such as Google or Microsoft Entra ID. Django still requires a local custom `User` record as the application's principal for domain foreign keys, profiles, audit history, and server-side sessions; it is a local application projection, not a second password authority. After a successful OIDC login, provision or resolve that record using the validated `(issuer, subject)` mapping. Do not use email as the identity key, duplicate Keycloak passwords in Django, or copy Keycloak group/role claims into application permissions automatically. Django Groups/permissions remain the source for platform-wide application authorization, while tenant access comes from Django `Membership`. Keycloak is the broker/IdP for platform login, not a customer-facing OIDC provider; issuing tokens to customer applications would be a separate capability with its own security requirements.

Initial OIDC integration uses Keycloak Authorization Code Flow with PKCE S256 and server-side Django sessions. External identities are matched only by the verified `(issuer, subject)` tuple. Email must be verified to provision a local account; an email collision never triggers automatic linking. The local development realm may use a fixed development-only client secret, but that value must never be reused outside local development.

Authorization has two scopes: Django Groups/permissions are for platform-wide application permissions; organization Membership roles are tenant-specific. A successful login or automatic account provisioning grants no organization membership by itself. Normal application users authenticate through Keycloak; their Django password must be unusable. Any emergency Django-only break-glass login must be a separately documented and tightly restricted operator path, not an automatic fallback.

### Default groups and initial root account

Create the following Django Groups idempotently during platform initialization, with permissions assigned explicitly (least privilege):

| Group | Scope and intended access |
|---|---|
| `Root` | Platform owner account (the project owner); the local Django principal linked to the explicitly designated Keycloak identity has `is_superuser=True` and full platform access. Never grant this group from an IdP claim or automatically. |
| `Admin` | Platform administration permissions only, explicitly listed; does not imply unrestricted tenant data access. Organization administrators are represented by Membership roles. |
| `User` | Default authenticated platform access with no elevated permissions. |
| `Support` | Optional audited support operations, without implicit access to tenant data. |

Provide a one-time bootstrap command to link an explicitly designated Keycloak identity to its local Django principal, then promote it to the initial root account. Require an explicit issuer/subject or a securely verified operator-selected identity; never identify it by email alone, ship a default account, seed root in fixtures, or expose credentials in logs. The command must be idempotent, assign `is_staff=True` and `is_superuser=True`, and add the `Root` group. Protect the Keycloak account with MFA and audit sensitive owner actions. Newly provisioned users receive `User` only and no tenant membership. IdP claims must not assign privileged groups. Add tests for bootstrap idempotency and permission boundaries between Root, Admin, User, and tenant Membership roles.

Use Django's built-in `auth.Group` and `auth.Permission` tables for platform-wide groups and permissions; do not create a second generic role/group-permission system. Keep the default platform groups to `Root`, `Admin`, and `User`. `Admin` is for platform administration only; tenant administrators are assigned an organization role on `Membership`. Organization-level roles are a separate concept attached to `Membership`. Start with a fixed role field/choices on Membership (for example OWNER, ADMIN, MANAGER, SALES, WAREHOUSE, ACCOUNTANT, VIEWER); create a configurable organization Role table only if customers need custom roles later. The platform `Root` owner is distinct from an organization's `OWNER` membership role. If internal support staff later need cross-tenant access, define a separate narrowly scoped and audited support workflow rather than adding a generic Employee group.

## 3.2 Organizations

Responsibilities:
- Organization creation.
- Organization settings.
- Organization membership.
- Employee invitations.
- Organization status.
- Ownership transfer.

Roles:
- OWNER
- ADMIN
- MANAGER
- SALES
- WAREHOUSE
- ACCOUNTANT
- VIEWER

## 3.3 Tenancy

**Status:** Done in `backend/apps/tenancy` (context resolution, DRF permission classes, role capabilities, scoped querysets, plan-limit hook) with isolation tests for every panel endpoint; see [extensions.md](extensions.md). RLS: optional at the end of v1.0, otherwise v2.

Responsibilities:
- Resolve current tenant.
- Enforce tenant boundaries.
- Provide tenant-aware query services.
- Validate organization membership.
- Apply PostgreSQL Row-Level Security.

Every tenant-owned entity must be scoped to an organization.

Never trust tenant IDs supplied by the frontend.

## 3.4 Stores

Responsibilities:
- Store creation.
- Store configuration.
- Store domains.
- Store branding.
- Store currency.
- Store locale.
- Store timezone.
- Store status.

One organization can own multiple stores.

## 3.5 Catalog

Responsibilities:
- Products.
- Categories.
- Product variants.
- SKU management.
- Product attributes.
- Images.
- Product descriptions.
- Physical and digital product types.

Product types:
- PHYSICAL
- DIGITAL

Product status:
- DRAFT
- ACTIVE
- ARCHIVED

Digital products must support downloadable assets and configurable delivery policies.

## 3.6 Pricing

**Status:** Prices per currency, per-store and per-product VAT rates (orders keep a VAT breakdown per rate) and discount codes (percent, amount, free shipping; limits and dates) are Done. Automatic promotional pricing: v2.

Responsibilities:
- Product prices.
- Currency.
- Discounts.
- Promotional pricing.
- Tax configuration.

Use Decimal for all monetary values.

Never use floating-point arithmetic for money.

## 3.7 Inventory

Responsibilities:
- Warehouses.
- Stock levels.
- Stock movements.
- Stock reservations.
- Inventory adjustments.

Physical products require inventory tracking.

Digital products do not require physical stock.

The current baseline stores on-hand and reserved quantities per warehouse and variant. Confirming a draft order reserves all its physical stock in one warehouse; cancellation releases it; marking the order shipped deducts it and records a stock movement. If no one warehouse can fulfill all lines, confirmation is rejected. This is an initial merchant-admin workflow; split-warehouse fulfillment and reservation expiry remain future work.

## 3.8 Customers

Responsibilities:
- Customer profiles.
- Customer addresses.
- Customer contact information.
- Customer order history.
- Guest checkout support.

Customers currently belong to a tenant and can have multiple billing and shipping addresses, with at most one default address per type. Orders reuse customer profiles by normalized email and snapshot explicitly selected addresses or the customer's defaults at creation. Full checkout address validation remains future work.

## 3.9 Carts

Responsibilities:
- Shopping carts.
- Cart items.
- Quantity updates.
- Cart expiration.
- Price validation.

Never trust prices sent by the frontend. Recalculate all prices on the backend.

See [cart and checkout design](cart-checkout-design.md) for the proposed guest-cart token, API boundaries, expiration, and implementation sequence.

## 3.10 Checkout

Responsibilities:
- Cart validation.
- Address validation.
- Tax calculation.
- Shipping calculation.
- Inventory reservation.
- Order creation.

Checkout must be transactional and protected against duplicate requests.

## 3.11 Orders

Responsibilities:
- Order creation.
- Order lifecycle.
- Order items.
- Order history.
- Cancellation.
- Refund coordination.

Order statuses:

- PENDING_PAYMENT
- PAID
- PROCESSING
- PARTIALLY_FULFILLED
- FULFILLED
- CANCELLED
- REFUNDED
- PARTIALLY_REFUNDED

Order items must preserve historical product names, SKUs, prices, tax amounts and product types.

The current admin MVP uses `draft`, `confirmed`, `processing`, `shipped`, `completed`, `cancelled`, and `refunded` statuses. It records each status transition and snapshots product name, SKU, quantity, unit price, and currency. `confirmed` reserves stock and `shipped` consumes it. These statuses do not represent payment capture or actual carrier fulfillment; payment, tax, shipment, returns, and refund integrations remain separate work.

## 3.12 Payments

**Status:** Done in `backend/apps/payments` (step 4): provider interface and registry, bank transfer and test simulator providers, signed webhooks with `payment_events` (unique per provider event), amount checks, full and partial refunds, payment retry, expiry of unpaid orders. A real gateway adapter: **Pro** (provider not chosen yet, decision D3).

Responsibilities:
- Payment provider adapters.
- Payment initiation.
- Payment confirmation.
- Payment failures.
- Refunds.
- Provider webhooks.
- Idempotency.

Keep SaaS subscription billing separate from store customer payments.

## 3.13 Digital Delivery

**Status:** Done (step 5): versioned files in the private bucket, delivery on `order.paid`, signed links that expire after 5 minutes, download limits, access periods, download history, revocation. Delivery queue `commerce.digital_delivery`: v2 (handlers use `commerce.default`).

Responsibilities:
- Digital asset management.
- Download authorization.
- Download expiration.
- Download limits.
- Delivery records.

Files must be stored in private object storage. Downloads should use short-lived signed URLs.

## 3.14 Shipping

**Status:** Per-store shipping methods and rates are Done. Shipment records and tracking numbers: v2. Carrier integrations: v2.

Responsibilities:
- Shipping methods.
- Shipping rates.
- Shipment creation.
- Tracking numbers.
- Shipment status.

Only physical order items require shipping.

## 3.15 Notifications

Responsibilities:
- Order confirmation.
- Payment confirmation.
- Shipping notifications.
- Password/security notifications.
- Organization invitations.

## 3.16 Subscriptions

**Status:** Done in **Pro** (step 6, milestone M13): plans and limits in the database, operator limit overrides, Stripe Billing (Checkout, customer portal, webhooks) and a platform operator panel with suspension and an audit log. The Core provides only the limit-check hooks and the platform operator role. This module is what makes the project a SaaS template rather than a single store.

Responsibilities:
- SaaS subscription plans.
- Subscription lifecycle.
- Usage limits.
- Billing status.
- Feature entitlements.

Example plans:

| Plan | Stores | Products | Users |
|---|---:|---:|---:|
| Starter | 1 | 100 | 2 |
| Business | 3 | 5,000 | 10 |
| Professional | 10 | 50,000 | 50 |

These are initial product decisions and should be configurable in the database.

# 4. MULTI-TENANCY ARCHITECTURE

## 4.1 Database strategy

Shared database + shared schema.

Use `organization_id` as the canonical tenant key on organization-owned records (the organization is the tenant). Store-owned records also carry `store_id` where needed. Use this naming consistently in models, APIs, events, cache keys, storage paths, and constraints; avoid introducing a second `tenant_id` column for the same relationship.

The tenant context is resolved from:
1. Authenticated user.
2. Active organization membership.
3. Requested store, if applicable.
4. Server-side authorization checks.

The frontend must never establish tenant ownership by sending an arbitrary tenant ID.

## 4.2 Isolation requirements

- Every organization-owned queryset must be scoped by `organization_id`.
- Every write must validate tenant ownership.
- Foreign keys must not permit cross-tenant relationships.
- Composite database constraints should protect tenant-specific relationships.
- PostgreSQL RLS should provide additional isolation.
- Background workers must receive and validate tenant context.
- Cache keys must include tenant identifiers.
- File storage paths must be tenant-scoped.

## 4.3 Database RLS

Use transaction-local PostgreSQL settings to establish the active tenant. Set the tenant context inside the same database transaction as the protected queries, and reset it automatically at transaction end. Define a separate, explicitly audited path for platform-wide operations.

Policies must be tested with the actual application database role. Treat RLS as defense in depth alongside application-level authorization; it does not replace scoped querysets or object permission checks.

Do not use a database owner or BYPASSRLS role for ordinary application requests.

# 5. DATABASE DESIGN

Use UUID primary keys.

Use UTC timestamps.

Use Decimal fields for financial data.

## 5.1 Main entities

### SaaS domain

- users
- organizations
- memberships
- invitations
- stores
- store_domains
- plans
- subscriptions
- subscription_entitlements

### Commerce domain

- products
- product_variants
- categories
- product_categories
- product_images
- prices
- warehouses
- stock_items
- stock_movements
- stock_reservations

### Customer domain

- customers
- customer_addresses
- carts
- cart_items

### Order domain

- orders
- order_items
- payments
- payment_events
- refunds
- shipments
- digital_assets
- digital_deliveries

### Infrastructure domain

- outbox_events
- idempotency_keys
- audit_logs
- webhook_endpoints
- webhook_deliveries

## 5.2 Entity Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : has
    ORGANIZATION ||--o{ MEMBERSHIP : contains
    ORGANIZATION ||--o{ STORE : owns
    ORGANIZATION ||--o{ SUBSCRIPTION : subscribes
    PLAN ||--o{ SUBSCRIPTION : defines

    STORE ||--o{ PRODUCT : contains
    STORE ||--o{ CUSTOMER : serves
    STORE ||--o{ ORDER : receives
    STORE ||--o{ WAREHOUSE : operates

    PRODUCT ||--o{ PRODUCT_VARIANT : has
    PRODUCT }o--o{ CATEGORY : categorized_as
    PRODUCT_VARIANT ||--o{ PRICE : priced_as
    PRODUCT_VARIANT ||--o{ STOCK_ITEM : stocked_as
    WAREHOUSE ||--o{ STOCK_ITEM : stores

    CUSTOMER ||--o{ CART : owns
    CART ||--o{ CART_ITEM : contains
    PRODUCT_VARIANT ||--o{ CART_ITEM : selected

    CUSTOMER ||--o{ ORDER : places
    ORDER ||--o{ ORDER_ITEM : contains
    PRODUCT_VARIANT ||--o{ ORDER_ITEM : referenced
    ORDER ||--o{ PAYMENT : paid_by
    PAYMENT ||--o{ PAYMENT_EVENT : receives
    ORDER ||--o{ SHIPMENT : fulfilled_by

    PRODUCT ||--o{ DIGITAL_ASSET : provides
    ORDER_ITEM ||--o{ DIGITAL_DELIVERY : grants
    DIGITAL_ASSET ||--o{ DIGITAL_DELIVERY : delivered_as

    ORDER ||--o{ STOCK_RESERVATION : reserves
    STOCK_ITEM ||--o{ STOCK_RESERVATION : allocated

    ORGANIZATION ||--o{ OUTBOX_EVENT : generates
    ORGANIZATION ||--o{ AUDIT_LOG : records
```

## 5.3 Critical table definitions

### organizations

- id UUID PK
- name VARCHAR(255)
- slug VARCHAR(100) UNIQUE
- status VARCHAR(30)
- created_at TIMESTAMPTZ
- updated_at TIMESTAMPTZ

### memberships

- id UUID PK
- organization_id UUID FK
- user_id UUID FK
- role VARCHAR(30)
- status VARCHAR(30)
- created_at TIMESTAMPTZ

Unique constraint: organization_id + user_id.

### stores

- id UUID PK
- organization_id UUID FK
- name VARCHAR(255)
- slug VARCHAR(100)
- default_currency CHAR(3)
- default_locale VARCHAR(10)
- timezone VARCHAR(50)
- status VARCHAR(30)
- created_at TIMESTAMPTZ

Unique constraint: organization_id + slug.

### products

- id UUID PK
- organization_id UUID FK
- store_id UUID FK
- product_type VARCHAR(20)
- name VARCHAR(255)
- slug VARCHAR(255)
- description TEXT
- status VARCHAR(20)
- created_at TIMESTAMPTZ
- updated_at TIMESTAMPTZ

### product_variants

- id UUID PK
- organization_id UUID FK
- product_id UUID FK
- sku VARCHAR(100)
- attributes JSONB
- status VARCHAR(20)

Unique constraint: organization_id + sku.

### prices

- id UUID PK
- organization_id UUID FK
- variant_id UUID FK
- amount NUMERIC(12,2)
- currency CHAR(3)
- created_at TIMESTAMPTZ

### stock_items

- id UUID PK
- organization_id UUID FK
- warehouse_id UUID FK
- variant_id UUID FK
- quantity INTEGER
- reserved_quantity INTEGER

Unique constraint: warehouse_id + variant_id.

### orders

- id UUID PK
- organization_id UUID FK
- store_id UUID FK
- customer_id UUID FK NULL
- order_number VARCHAR(50)
- status VARCHAR(30)
- currency CHAR(3)
- subtotal NUMERIC(12,2)
- tax_total NUMERIC(12,2)
- shipping_total NUMERIC(12,2)
- grand_total NUMERIC(12,2)
- created_at TIMESTAMPTZ

Unique constraint: organization_id + order_number.

### order_items

- id UUID PK
- organization_id UUID FK
- order_id UUID FK
- product_id UUID FK NULL
- variant_id UUID FK NULL
- product_name VARCHAR(255)
- sku VARCHAR(100)
- product_type VARCHAR(20)
- quantity INTEGER
- unit_price NUMERIC(12,2)
- tax_amount NUMERIC(12,2)
- total NUMERIC(12,2)

Historical product data must remain available even if the original product is deleted.

### payments

- id UUID PK
- organization_id UUID FK
- order_id UUID FK
- provider VARCHAR(50)
- provider_reference VARCHAR(255)
- status VARCHAR(30)
- amount NUMERIC(12,2)
- currency CHAR(3)
- created_at TIMESTAMPTZ

Provider webhook event IDs must be unique within their provider scope.

### outbox_events

- id UUID PK
- organization_id UUID FK NULL
- aggregate_type VARCHAR(100)
- aggregate_id UUID
- event_type VARCHAR(150)
- payload JSONB
- created_at TIMESTAMPTZ
- published_at TIMESTAMPTZ NULL
- attempts INTEGER

Add indexes for unpublished events and event creation time.

# 6. REST API CONTRACTS

Base URL:

`/api/v1/`

Format: JSON.

Authentication: secure session/BFF for administrative applications.

Storefront endpoints may support guest checkout with restricted access.

## 6.1 Authentication

| Method | Endpoint | Description |
|---|---|---|
| GET | /auth/login | Start login |
| GET | /auth/callback | OIDC callback |
| POST | /auth/logout | End session |
| GET | /auth/me | Current user |
| GET | /auth/organizations | Available organizations |
| POST | /auth/organizations/select | Select active organization |

The backend validates the OIDC identity and membership.

## 6.2 Organizations

| Method | Endpoint | Description |
|---|---|---|
| GET | /organizations | List organizations |
| POST | /organizations | Create organization |
| GET | /organizations/{id} | Organization details |
| PATCH | /organizations/{id} | Update organization |
| GET | /organizations/{id}/members | List members |
| POST | /organizations/{id}/invitations | Invite member |

## 6.3 Stores

| Method | Endpoint | Description |
|---|---|---|
| GET | /stores | List stores |
| POST | /stores | Create store |
| GET | /stores/{id} | Store details |
| PATCH | /stores/{id} | Update store |
| GET | /stores/{id}/domains | List domains |

## 6.4 Products

| Method | Endpoint | Description |
|---|---|---|
| GET | /products | List products |
| POST | /products | Create product |
| GET | /products/{id} | Product details |
| PATCH | /products/{id} | Update product |
| DELETE | /products/{id} | Archive product |
| POST | /products/{id}/images | Upload product image |
| GET | /categories | List categories |
| POST | /categories | Create category |

Pagination:
- page
- page_size
- search
- ordering

Default page size: 25.

Maximum page size: 100.

## 6.5 Inventory

| Method | Endpoint | Description |
|---|---|---|
| GET | /warehouses | List warehouses |
| POST | /warehouses | Create warehouse |
| GET | /inventory | Inventory overview |
| POST | /inventory/adjustments | Adjust inventory |
| GET | /inventory/movements | Movement history |

## 6.6 Customers

| Method | Endpoint | Description |
|---|---|---|
| GET | /customers | List customers |
| POST | /customers | Create customer |
| GET | /customers/{id} | Customer details |
| PATCH | /customers/{id} | Update customer |
| GET | /customers/{id}/orders | Customer orders |

## 6.7 Cart and Checkout

| Method | Endpoint | Description |
|---|---|---|
| GET | /cart | Current cart |
| POST | /cart/items | Add item |
| PATCH | /cart/items/{id} | Change quantity |
| DELETE | /cart/items/{id} | Remove item |
| POST | /checkout | Submit checkout |

## 6.8 Orders

| Method | Endpoint | Description |
|---|---|---|
| GET | /orders | List orders |
| GET | /orders/{id} | Order details |
| POST | /orders/{id}/cancel | Cancel order |
| POST | /orders/{id}/refunds | Request refund |
| GET | /orders/{id}/shipments | List shipments |

## 6.9 Payments

| Method | Endpoint | Description |
|---|---|---|
| POST | /payments | Initiate payment |
| GET | /payments/{id} | Payment details |
| POST | /payments/webhooks/{provider} | Provider webhook |

Webhook endpoints must validate provider signatures.

## 6.10 Standard API response

**Status:** Dropped (decided 2026-11-22). Resources are returned without a `data` envelope; lists use DRF page-number pagination (`count`, `next`, `previous`, `results`); errors use the DRF format (`{"detail": "..."}` or field errors); the request ID is in the `X-Request-ID` header. Reason: DRF standard, simpler generated client types. The examples below are kept for reference only.

Success:

```json
{
  "data": {
    "id": "uuid",
    "name": "Example Product"
  }
}
```

Paginated response:

```json
{
  "data": [],
  "pagination": {
    "page": 1,
    "page_size": 25,
    "total": 100
  }
}
```

Error:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid request",
    "details": {
      "name": ["This field is required."]
    },
    "request_id": "uuid"
  }
}
```

Use HTTP status codes consistently:
- 200 – successful read/update.
- 201 – created.
- 204 – deleted.
- 400 – validation error.
- 401 – unauthenticated.
- 403 – insufficient permissions.
- 404 – resource not found or inaccessible.
- 409 – conflict.
- 429 – rate limited.
- 500 – unexpected server error.

Use UUIDs in public API resources.

Use idempotency keys for checkout, payments and other operations that must not be repeated.

# 7. EVENT-DRIVEN ARCHITECTURE

## 7.1 RabbitMQ exchanges

**Status:** The transactional outbox, idempotent consumers, retries and dead letters are Done (see [events-outbox.md](events-outbox.md)). The `commerce.events` topic exchange for external consumers: v2.

Exchange:

`commerce.events`

Type: topic.

Routing keys:

- catalog.product.created
- catalog.product.updated
- inventory.stock.reserved
- inventory.stock.released
- order.created
- order.paid
- order.cancelled
- payment.succeeded
- payment.failed
- shipment.created
- digital.delivery.created

## 7.2 Queue structure

- commerce.notifications
- commerce.payments
- commerce.inventory
- commerce.digital_delivery
- commerce.analytics

## 7.3 Event envelope

```json
{
  "event_id": "uuid",
  "event_type": "order.created",
  "event_version": 1,
  "organization_id": "uuid",
  "store_id": "uuid",
  "aggregate_id": "uuid",
  "occurred_at": "2026-11-17T12:00:00Z",
  "correlation_id": "uuid",
  "payload": {}
}
```

## 7.4 Reliability

- Transactional Outbox.
- Publisher confirmations.
- Durable queues.
- Persistent messages.
- Consumer idempotency.
- Retry with exponential backoff.
- Dead-letter queues.
- Monitoring.
- Event versioning.

Never assume that a RabbitMQ message is delivered exactly once.

Consumers must safely handle duplicate deliveries.

# 8. DIGITAL PRODUCTS

Digital products require their own fulfillment workflow.

Requirements:
- Private file storage.
- Asset versioning.
- Download authorization.
- Expiring download links.
- Download limits.
- Purchase verification.
- Download audit history.

Digital products must not be included in physical shipping calculations.

Mixed orders can contain physical and digital items.

The digital fulfillment workflow must be independent of the physical shipment workflow.

# 9. SECURITY REQUIREMENTS

**Status:** Reviewed before publication (step 9, 2026-11-23). Current model, review results and known limits: [security.md](security.md).

## Authentication
- OIDC Authorization Code Flow.
- PKCE.
- Secure session cookies.
- CSRF protection.
- MFA through Keycloak.
- Session revocation.

## Authorization
- Role-based permissions.
- Organization membership validation.
- Tenant isolation.
- Object-level access control.
- Platform roles separated from organization roles.

## Data security
- TLS.
- Secrets outside source control.
- Private object storage.
- Secure file validation.
- Audit logging.
- Database backups.
- Data retention policies.

## Application security
- Input validation.
- SQL injection protection.
- XSS protection.
- CORS configuration.
- Rate limiting.
- Webhook signature verification.
- Idempotency.
- Security headers.

# 10. DOCKER DEPLOYMENT

## 10.1 Required services

**Status:** The current Compose file differs from this list. One React application serves both the admin panel and the storefront (no separate `storefront` service). Valkey replaces Redis because of licensing. The outbox dispatcher runs as a Celery task, not as a separate `outbox_publisher` service. Mailpit is added for local email. A `db-backup` container: v1.0 (step 7).

Development and initial production services:

- nginx
- backend
- frontend
- storefront
- postgres
- rabbitmq
- redis
- keycloak
- celery_worker
- celery_beat
- outbox_publisher
- object-storage

## 10.2 Deployment commands

Development:

```bash
docker compose up -d --build
```

Logs:

```bash
docker compose logs -f backend
```

Migrations:

```bash
docker compose exec backend \
  python manage.py migrate
```

Tests:

```bash
docker compose exec backend \
  pytest
```

Production:

```bash
docker compose \
  -f docker-compose.yml \
  -f docker-compose.prod.yml \
  up -d --build
```

The production configuration must:
- Run non-root containers.
- Use dedicated secrets.
- Use persistent volumes.
- Expose only required public ports.
- Use TLS.
- Configure database backups.
- Include health checks.
- Configure restart policies.
- Pin container image versions.
- Protect management interfaces.
- Define resource limits.

Docker Compose is the deployment mechanism, not a substitute for high availability. A single-host deployment still has a single-host failure domain.

# 11. OBSERVABILITY

**Status:** JSON logs, request IDs (`X-Request-ID`), `/api/health/live` and `/api/health/ready`: Done (step 3). Error tracking, queue and task monitoring: v2.

Required:
- Structured JSON logs.
- Request correlation IDs.
- Error tracking.
- Database performance monitoring.
- RabbitMQ queue monitoring.
- Celery task monitoring.
- Application health checks.
- Container health checks.

Initial health endpoints:

- GET /health/live
- GET /health/ready

Readiness should verify critical dependencies without exposing credentials or sensitive infrastructure details.

# 12. TESTING STRATEGY

## Backend
- Model tests.
- Service tests.
- API tests.
- Permission tests.
- Tenant isolation tests.
- Integration tests.
- Event processing tests.

## Frontend
- Component tests.
- Form validation tests.
- API integration tests.
- Authentication flow tests.
- E2E tests.

## Critical security tests

1. Tenant A cannot access Tenant B products.
2. Tenant A cannot update Tenant B orders.
3. An organization member cannot access an organization after membership revocation.
4. Unauthorized users cannot perform administrative operations.
5. Duplicate payment webhooks cannot duplicate payment processing.
6. Duplicate messages cannot duplicate business operations.
7. RabbitMQ outages do not lose committed business events.
8. Digital assets cannot be downloaded without authorization.

# 13. FIRST SPRINT – FOUNDATION

**Sprint duration:** 5 working days.

**Goal:** Create a working development environment with the backend, frontend, database and infrastructure running in Docker.

## Day 1 – Repository and architecture

Tasks:
- Create monorepo.
- Configure Git.
- Add AGENTS.md.
- Create architecture documentation.
- Create backend directory structure.
- Create frontend directory structure.
- Add .env.example.
- Configure .gitignore.

Deliverable:
A documented repository skeleton.

## Day 2 – Django backend

Tasks:
- Configure Django.
- Configure Django REST Framework.
- Configure PostgreSQL.
- Configure environment settings.
- Add health endpoints.
- Configure pytest.
- Add Ruff.
- Add OpenAPI generation.
- Create initial migrations.

Deliverable:
A running Django API connected to PostgreSQL.

## Day 3 – React frontend

Tasks:
- Create Vite React TypeScript application.
- Configure Material UI theme and component system.
- Configure routing.
- Add application layout.
- Configure API client.
- Configure TanStack Query.
- Configure Zod.
- Add frontend linting.
- Add Vitest.

Deliverable:
A working frontend connected to the backend.

## Day 4 – Infrastructure

Tasks:
- Add Docker Compose.
- Configure PostgreSQL.
- Configure RabbitMQ.
- Configure Redis.
- Configure Keycloak.
- Configure Nginx.
- Configure local S3-compatible object storage.
- Add Celery worker.
- Add health checks.

Deliverable:
All required infrastructure services running in Docker.

## Day 5 – Integration and quality

Tasks:
- Verify frontend/backend connectivity.
- Verify PostgreSQL persistence.
- Verify RabbitMQ connectivity.
- Verify Celery execution.
- Verify Redis connectivity.
- Verify Keycloak availability.
- Add CI workflow.
- Add integration tests.
- Document startup procedures.

Deliverable:
A reproducible development environment.

# 14. SPRINT ACCEPTANCE CRITERIA

Sprint 1 is complete only when:

- [ ] Repository builds successfully.
- [ ] All Docker services start.
- [ ] Django connects to PostgreSQL.
- [ ] Database migrations execute successfully.
- [ ] React frontend loads.
- [ ] Frontend can call backend health endpoint.
- [ ] RabbitMQ accepts connections.
- [ ] Celery executes a test task.
- [ ] Redis is accessible.
- [ ] Keycloak starts.
- [ ] Local object storage starts.
- [ ] Backend tests pass.
- [ ] Frontend tests pass.
- [ ] CI pipeline passes.
- [ ] README contains installation instructions.

# 15. DEFERRED FEATURES

Do not implement these in Sprint 1:

- Customer-facing OIDC provider / identity-as-a-service functionality.
- Complete multi-tenant business logic.
- Product catalog.
- Checkout.
- Real payment processing.
- Shipping integrations.
- Marketplace integrations.
- Advanced analytics.
- Subscription billing.
- Kubernetes.
- Microservices.

These features will be implemented in subsequent sprints after the foundation is stable.

# 16. DEFINITION OF DONE

A feature is considered complete when:

1. Business logic is implemented.
2. Permissions are enforced.
3. Tenant isolation is verified.
4. Database migrations are included.
5. Automated tests are written.
6. API documentation is updated.
7. Logging is implemented where appropriate.
8. No secrets are committed.
9. Relevant linting and type checks pass.
10. Documentation is updated.

# 17. PROJECT MILESTONES

For the implementation state of each milestone, completed decisions, current limitations, and the recommended resume point, see [implementation-status.md](implementation-status.md). The milestone table below remains the target plan; it does not imply that each milestone is complete.

| Milestone | Target |
|---|---|
| M1 | Development foundation |
| M2 | Identity and multi-tenancy |
| M3 | Product catalog |
| M4 | Inventory |
| M5 | Customers and carts |
| M6 | Orders and checkout |
| M7 | RabbitMQ event processing |
| M8 | Digital delivery |
| M9 | Payment integration |
| M10 | Frontend management panel |
| M11 | Storefront |
| M12 | Production readiness and online demo |
| M13 | SaaS subscriptions and platform operator panel |
| M14 | Quality and buyer package (CI, OpenAPI, frontend tests, documentation, license) |

---

# FINAL ARCHITECTURAL DECISION

Commerce Platform v1 will be a modular, multi-tenant SaaS commerce system.

The first release prioritizes:
- Strong tenant isolation.
- Secure identity management.
- Reliable transactional processing.
- Physical and digital products.
- Modular backend boundaries.
- Maintainable frontend architecture.
- Reproducible Docker deployment.

The application will remain a modular monolith until real scaling requirements justify extracting individual services.

**Implementation starts with Sprint 1 – Foundation.**

## 18. OPEN PRODUCT AND IMPLEMENTATION DECISIONS

Resolve these before implementing the affected features:

Status on 2026-11-20: decision 1 is deferred to v2 (no customer-facing OIDC issuance in v1.0). Decision 2 is resolved: the storefront is part of v1.0 and lives in the same React application as the admin panel. Decision 3: the launch market is Poland (PLN) and the reference payment provider is open (D3 in [implementation-status.md](implementation-status.md)). Decision 4: the admin API uses the organization selected in the server session; the storefront resolves the store by UUID; custom domains are v2. Decision 5: open until step 9.

1. **SSO product scope:** The initial spec integrates Keycloak as an external IdP. Decide separately whether the SaaS must also issue OIDC tokens to customer applications. If yes, define supported flows, tenant-specific issuers/domains, client registration, consent, token/session lifecycle, and enterprise federation requirements before choosing the identity architecture.
2. **Storefront scope:** Sprint 1 mentions a separate `storefront`, but the frontend stack describes one React application. Decide whether the customer-facing storefront is part of v1 and whether it is a separate app from the merchant administration UI.
3. **Payments and SaaS billing:** Select providers and define supported launch countries/currencies before checkout, refunds, or subscription billing implementation.
4. **Tenant resolution:** Specify how organization context is selected for admin APIs and how store context is resolved for public storefront requests, including custom domain verification and collision handling.
5. **Privacy and retention:** Define data retention/deletion, export, audit log retention, and backup retention before production launch.

These decisions do not block the containerized foundation, but they do block the corresponding identity, storefront, payment, and production data lifecycle work.
