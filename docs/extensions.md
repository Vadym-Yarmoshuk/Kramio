# Extensions and tenancy

This guide is for developers who add features to the template, for example the Pro
modules. It covers the tenancy layer that every merchant-panel endpoint uses and the
extension points that let a module plug in without changing Core files.

**Rule of the open-core split:** the Core never imports module code. A module imports
only the Core's public helpers listed here.

## Tenancy (backend)

The organization is the tenant. The server selects it (session key set when the user
picks an organization) and re-checks the active membership on every request. The
client never sends the tenant ID.

| Helper | Module | Use |
|---|---|---|
| `TenantMember` | `backend.apps.tenancy.permissions` | DRF permission: signed in and a member of the selected organization; otherwise 400 `no_active_organization` |
| `allows(capability)` | same | DRF permission: the member's role must have `capability` for writes (POST, PUT, PATCH, DELETE) |
| `tenant_permissions(capability=None)` | same | Shortcut: `[TenantMember]` or `[TenantMember, allows(capability)]` |
| `current_tenant(request)` | `backend.apps.tenancy.context` | `TenantContext` with `organization`, `organization_id`, `role`, `user`, `can()` |
| `TenantManager` / `for_tenant()` | `backend.apps.tenancy.querysets` | `objects = TenantManager()` on every model with an `organization` field; query with `Model.objects.for_tenant(tenant)` |
| `Capability`, `register_capability()` | `backend.apps.tenancy.capabilities` | Role → capability table; modules add their own |
| `enforce_limit()`, `register_limit_checker()` | `backend.apps.tenancy.limits` | Plan limits (the Core has none) |

A panel endpoint looks like this:

```python
@api_view(["GET", "POST"])
@permission_classes(tenant_permissions(Capability.MANAGE_STORES))
def stores(request):
    tenant = current_tenant(request)
    if request.method == "GET":
        return Response(StoreSerializer(Store.objects.for_tenant(tenant), many=True).data)
    enforce_limit(tenant.organization, Resource.STORES)
    ...
```

Return 404 for objects of other organizations: look them up through `for_tenant()`,
never with a bare `Model.objects.get(pk=...)`.

### Tests that protect isolation

`backend/apps/tenancy/tests/test_isolation.py` runs every method of every panel endpoint
as a member of organization A with the IDs of organization B and checks that:

- no successful response contains B's data, and requests on B's objects never succeed;
- B's data does not change;
- no foreign key links objects of two organizations;
- a viewer cannot write, and without a selected organization every endpoint answers 400.

A new panel URL that is missing from `ENDPOINTS` in that test makes the suite fail. A new
model with an `organization` field and without `TenantManager` fails as well. Endpoints of
extensions (under their `api_prefix`) are skipped there: each module tests the isolation
of its own endpoints.

### Platform operators

Platform roles are Django groups, separate from organization roles. A **platform
operator** is Root (the superuser from `bootstrap_root`) or a member of the `Admin` group.

| Helper | Module | Use |
|---|---|---|
| `is_platform_operator(user)` | `backend.apps.accounts.permissions` | `True` for Root and the `Admin` group |
| `IsPlatformOperator` | same | DRF permission for platform endpoints (for example an operator panel) |

`GET /api/v1/identity/auth/me/` returns `is_platform_operator`, and a frontend navigation
item with `platformOnly: true` is shown only to operators. The role gives no access to
organization data by itself; the module's endpoints decide what operators can see.

## Backend extension points

An extension is a Django app listed in the `KRAMIO_EXTENSIONS` environment variable
(comma-separated). Its `AppConfig` subclasses `ExtensionConfig`:

```python
# kramio_pro/billing/apps.py
from backend.apps.extensions.base import ExtensionConfig
from backend.apps.tenancy.capabilities import register_capability
from backend.apps.tenancy.limits import register_limit_checker


class BillingConfig(ExtensionConfig):
    name = "kramio_pro.billing"
    api_urls = "kramio_pro.billing.urls"  # mounted at /api/v1/billing/
    api_prefix = "billing"

    def ready(self):
        register_capability("billing.manage", {"owner"})
        register_limit_checker(check_plan_limits)
```

```bash
KRAMIO_EXTENSIONS=kramio_pro.billing,kramio_pro.payments
```

| Hook | How |
|---|---|
| Models and migrations | Regular Django app models; use `TenantManager` for organization data |
| API endpoints | `api_urls` + `api_prefix` (Core prefixes such as `orders` are reserved) |
| API key access | `api_key_access = False` keeps organization API keys out of the module's endpoints (billing, administration); see [api-keys.md](guides/api-keys.md) |
| Role capabilities | `register_capability(name, roles)` in `ready()` |
| Plan limits | `register_limit_checker(fn)`; raise `LimitExceeded(resource, limit)` → HTTP 403 `{"detail", "code": "plan_limit_reached", "resource", "limit"}` |
| Domain events | `handlers.py` with `@subscribe("order.paid", ...)` is discovered automatically (see [events-outbox.md](events-outbox.md)) |
| Payment providers | `register_provider(MyProvider())` in `ready()`; see below |
| Shipping carriers | `register_carrier(MyCarrier())` in `ready()`; see below |

A complete minimal extension used by the tests: `backend/apps/extensions/tests/example_extension/`.

## Developing a module locally

Keep the module's repository next to the Core and mount it with a Compose override:

```text
Projects/
  app/            the Core
  Kramio-pro/     a module repository (for example the private Pro package)
```

`compose.override.yaml` in the Core root (git-ignored, Compose loads it automatically):

```yaml
x-module: &module
  volumes:
    - ../Kramio-pro:/app/pro:ro
  environment:
    PYTHONPATH: /app/backend:/app/pro
    KRAMIO_EXTENSIONS: kramio_pro.stripe_payments
    KRAMIO_EXTENSIONS_REQUIREMENTS: /app/pro/requirements.txt

services:
  backend: *module
  celery-worker: *module
  celery-beat: *module
```

The container entrypoint (`backend/docker-entrypoint.sh`) installs the packages listed in
`KRAMIO_EXTENSIONS_REQUIREMENTS` before Django or Celery starts. Run the module's tests in
the Core container: `docker compose run --rm backend uv run --no-sync pytest /app/pro`.
Frontend module folders (`frontend/src/modules/*/`) are git-ignored in the Core, so module
code cannot be committed to the open-source repository by mistake.

## Payment providers

A payment gateway (Stripe, Przelewy24, PayU, ...) is an adapter that subclasses
`backend.apps.payments.providers.PaymentProvider`:

| Method | Responsibility |
|---|---|
| `start(payment)` | Create the payment at the provider. Return `PaymentStart(redirect_url=..., provider_reference=...)`; the buyer is sent to `redirect_url`. Use `buyer_return_url(payment)` as the success/cancel URL. |
| `parse_webhook(request)` | Verify the signature (raise `InvalidWebhook` otherwise) and translate the body into `ProviderEvent`s (`payment.succeeded`, `payment.failed`, `refund.succeeded`, `refund.failed`). |
| `refund(payment, amount)` | Return money; `RefundResult(succeeded=..., pending=True)` when the provider confirms later by webhook. |
| `payment_deadline(payment)` | When an unpaid order is cancelled and its stock released. |
| `is_available(settings_row)` | Whether checkout offers it for a store. |
| `test_only` (class attribute) | `True` for a simulator that never takes real money. The getting-started checklist does not count it as a payment method. |

Webhooks arrive at `POST /api/v1/payments/webhooks/<code>/`. The Core stores each event once
(unique provider + event ID), checks that amount and currency match the payment, and never
settles a closed attempt (`needs_review` instead). The adapter only translates. Core examples:
`providers/bank_transfer.py`, `providers/fake.py` (signed test webhooks).

## Shipping carriers

A parcel service (InPost, DPD, ...) is an adapter that subclasses
`backend.apps.shipping.carriers.Carrier`:

| Member | Responsibility |
|---|---|
| `code`, `name` | Stable code (stored on methods, orders and shipments) and the name the merchant sees. |
| `services()` | `CarrierService(code, name, pickup_point=..., parcels=((code, name), ...))` per service, for example a parcel locker (with pickup points) and a courier. |
| `is_available(store)` | Whether the store can use it, for example when its credentials are set. Methods of an unavailable carrier are not offered at checkout. |
| `search_points(store, service, query)`, `get_point(store, service, point_id)` | Pickup points for the checkout search, and one point to check the buyer's choice. |
| `create_shipment(shipment, request)` | Create the shipment at the carrier; return `ShipmentStart(reference, tracking_number, status)`. Raise `CarrierError` with a readable reason when the carrier refuses. |
| `labels`, `label(shipment)`, `label_ready(shipment)` | Set `labels = True` and return the label PDF. `label_ready()` says when the carrier has the label (default: when the shipment has a reference). |
| `tracking_url(shipment)` | A public tracking page for the buyer. |
| `refresh(shipment)` | `TrackingUpdate(event_id, status, occurred_at, tracking_number="")`s read from the carrier (polling). Carriers that create shipments asynchronously return `ShipmentStart` without a tracking number and give it later in an update. |
| `parse_webhook(request)` | Verify the request (raise `InvalidWebhook`) and return `WebhookUpdate(reference, update)`s. |

The Core does the rest:

- A delivery method names a carrier and a service (panel → store → Delivery methods).
- Checkout resolves the pickup point with `get_point()` before any lock is taken and keeps
  a snapshot on the order. A phone number is required for pickup points.
- A shipment is saved as `pending`, the carrier is called outside the transaction, then the
  result is saved (`created`, or `failed` with the reason).
- Tracking updates are stored once per event ID (`ShipmentEvent`); the latest one sets the
  status. Statuses: `created`, `in_transit`, `ready_for_pickup`, `delivered`, `returned`,
  `cancelled`.
- The order follows: the first shipment on its way moves a `processing` order to
  `shipped`; when every shipment is delivered, the order becomes `completed`. Both changes
  are recorded as made by the person who created the shipment.
- Webhooks arrive at `POST /api/v1/shipping/webhooks/<code>/` (a `GET` answers 200 for
  carriers that check the address first); the beat task
  `shipping.refresh_shipments` polls open shipments every 15 minutes (at most once per
  `SHIPPING_REFRESH_MINUTES`, 30 by default).
- Emails: the "shipped" email lists the tracking numbers; `ready_for_pickup` sends "your
  parcel is waiting at ...".

Core examples: `carriers/manual.py` (no integration: the merchant types the tracking number
and marks the parcel delivered) and `carriers/fake.py` (a simulator with pickup points,
labels, signed webhooks and tracking that moves one step per refresh; only with
`SHIPPING_FAKE_CARRIER=1`, never in production).

## Frontend extension points

A frontend module is a folder `frontend/src/modules/<name>/` with an `index.ts(x)` whose
default export is `defineModule({...})`. Modules are discovered at build time; the Core
ships with none.

```tsx
// frontend/src/modules/billing/index.tsx
import ReceiptRoundedIcon from '@mui/icons-material/ReceiptRounded';
import { defineModule } from '../types';
import TaxesTab from './TaxesTab';

export default defineModule({
  id: 'billing',
  routes: [{ path: 'billing', load: () => import('./BillingPage') }],
  navigation: [
    { id: 'billing', titleKey: 'billing.nav', href: '/billing', icon: <ReceiptRoundedIcon />,
      section: 'settings', permission: 'billing.manage' },
  ],
  storeSettingsTabs: [{ key: 'taxes', labelKey: 'billing.taxes', component: TaxesTab }],
  permissions: { 'billing.manage': ['owner'] }, // mirrors register_capability
});
```

| Hook | Notes |
|---|---|
| `routes` | Lazy-loaded pages inside the merchant panel; Core paths are reserved |
| `navigation` | Added to a Core section (`sales`, `catalog`, `settings`) or to a new section whose title is a translation key; hidden without `permission` |
| `storeSettingsTabs` | Extra tabs on the store settings page; the component gets `{ store, editable }` |
| `navigation[].platformOnly` | Show the item only to platform operators (backend: `IsPlatformOperator`) |
| `permissions` | Role lists for `session.can(...)`; must mirror the backend capabilities |
| Translations | `locales/en.json`, `locales/pl.json` next to `index.ts`; checked by `npm run i18n:check` (same keys in every language, no clash with Core keys) |

The registry rejects modules that reuse an ID, a Core route, an existing tab key or an
existing permission with other roles.
