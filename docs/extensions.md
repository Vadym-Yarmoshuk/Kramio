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
model with an `organization` field and without `TenantManager` fails as well.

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
| Role capabilities | `register_capability(name, roles)` in `ready()` |
| Plan limits | `register_limit_checker(fn)`; raise `LimitExceeded(resource, limit)` → HTTP 403 `{"detail", "code": "plan_limit_reached", "resource", "limit"}` |
| Domain events | `handlers.py` with `@subscribe("order.paid", ...)` is discovered automatically (see [events-outbox.md](events-outbox.md)) |

A complete minimal extension used by the tests: `backend/apps/extensions/tests/example_extension/`.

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
| `permissions` | Role lists for `session.can(...)`; must mirror the backend capabilities |
| Translations | `locales/en.json`, `locales/pl.json` next to `index.ts`; checked by `npm run i18n:check` (same keys in every language, no clash with Core keys) |

The registry rejects modules that reuse an ID, a Core route, an existing tab key or an
existing permission with other roles.
