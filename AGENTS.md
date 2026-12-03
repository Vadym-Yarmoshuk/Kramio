# Kramio: notes for AI coding agents

Kramio is a multi-tenant SaaS commerce template: Django 6.1 + DRF backend (modular
monolith in `backend/apps/`), React 19 + TypeScript + MUI 9 frontend (`frontend/`),
Keycloak (OIDC), PostgreSQL, Celery/RabbitMQ, Valkey, RustFS (S3). Open core: this
repository is MIT; Pro modules live in a separate private repository.

## Commands

Everything runs in Docker; use `just` (see `justfile`):

| Task | Command |
|---|---|
| Start the stack | `just up` (panel http://localhost:8080, storefront http://shop.localhost:8080) |
| All checks (run before you finish) | `just check` |
| Backend tests only | `just test -k <name>` |
| End-to-end tests | `just e2e` (stack running); includes axe accessibility checks |
| Traces (OpenTelemetry) | `just traces` (Jaeger at http://localhost:16686), then `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` in `.env` and `just up` |
| Visual tests | `just visual` (Storybook stories in both themes, in Docker); `just visual-update` after an intended UI change (commit the images) |
| After any API change | `just api-types` (OpenAPI schema + generated TS client; commit both) |
| After a model change | `just makemigrations`, then `just migrations-check` |
| Demo data | `just seed-demo` |
| Helm chart checks | `just helm-check` (lint, kubeconform, service versions against `compose.yaml`) |
| Local Kubernetes | `just kind-up` / `just kind-deploy` / `just kind-down` (kind, kubectl, helm; https://kramio.localhost) |
| Component catalogue | `just storybook` (http://localhost:6006); stories next to components as `*.stories.tsx` |
| Release | `docs/guides/releasing.md`: same version in `pyproject.toml`, `frontend/package.json` and `deploy/helm/kramio/Chart.yaml`, dated CHANGELOG section, tag `vX.Y.Z` on `main` |

## Rules that tests enforce

- **Tenancy.** Every panel endpoint uses `tenant_permissions(...)` and queries through
  `Model.objects.for_tenant(current_tenant(request))`. Never trust a tenant or
  organization ID from the client. Every model with an `organization` field uses
  `TenantManager`. A new panel URL must be added to `ENDPOINTS` in
  `backend/apps/tenancy/tests/test_isolation.py`; the test fails otherwise.
- **OpenAPI.** Every endpoint has `@extend_schema` with request and response types;
  `backend/tests/test_openapi.py` and `spectacular --fail-on-warn` fail otherwise. Name new
  enums in `ENUM_NAME_OVERRIDES` when drf-spectacular warns about a collision.
- **Translations.** UI text goes to both `frontend/src/i18n/locales/en.json` and
  `pl.json` (same keys; Polish plurals need `_one/_few/_many/_other`);
  `npm run i18n:check` fails otherwise.
- **Lint budget.** Oxlint runs with `--max-warnings=14`; do not add warnings.
- **Storefront without panel code.** The storefront is a separate app on its own host.
  Never import `src/admin/`, Data Grid or charts from `src/storefront/` or shared code;
  `npm run bundle:check` fails otherwise. Link to a store with `store.storefront_url`
  (backend: `store_base_url()`); inside the storefront app build paths with `storePath()`,
  because a store on its own domain has no `/store/<id>` prefix.
- **Hosts.** `ALLOWED_HOSTS` is `"*"`; `HostMiddleware` allows the platform's names
  (`PLATFORM_HOSTS`) and active store domains only. A store domain gets
  `config/urls_store_domain.py`: add a new storefront API route there too.
- **Deployment settings.** A new setting the backend reads in production also goes into the
  Helm chart (`deploy/helm/kramio/templates/configmap.yaml`, or a Secret key in
  `_helpers.tpl` `kramio.backendEnv`), `values.yaml` and `values.schema.json`. Service
  images in `values.yaml` follow `compose.yaml` (`scripts/chart_images.py` fails
  otherwise). Public routes go into `deploy/web/Caddyfile`.
- **Colours only in the theme.** Outside `frontend/src/theme/`, never set a colour,
  background or border: use a variant (`<Typography variant="hint">`), a role prop
  (`color="error"`, `color="textSecondary"`) or a part from `theme/layout.tsx`;
  `npm run theme:check` fails otherwise. See `docs/guides/theming.md`.

## Conventions

- **Business rules in services, thin views.** Money is `Decimal`, sent as strings.
- **Domain events** go through `record_event()` inside the same transaction as the change;
  handlers (`handlers.py`, `@subscribe`) must be safe to run more than once.
- **Concurrency:** check limits and counters under `select_for_update()`; never call an
  external service while holding a lock you do not need.
- **Idempotency** for anything a client or provider can repeat (checkout key, webhook
  event IDs, unique constraints).
- **Security:** storefront writes need CSRF (`storefront_api`); public file access only
  through checked, short-lived links; never log secrets or personal data.
- **Open core:** the Core never imports Pro code. Modules use the extension points in
  `docs/extensions.md` (payment providers, limit checker, capabilities, frontend modules).
- **Tests** for every behaviour change; for a security guard, check that the test fails
  when the guard is removed.
- **Files:** LF line endings (`.gitattributes`); keep `.env` out of commits and never print
  its secrets.
- **Docs:** English, short sentences, one idea per sentence. `docs/implementation-status.md`
  is the Polish plan and status; update it when a plan step changes.

## Layout

| Path | What |
|---|---|
| `backend/apps/<module>/` | models, `services.py`, `api.py`/`urls.py`, `serializers.py`, `handlers.py`, `tests/` |
| `backend/config/` | settings, URLs, Celery |
| `frontend/src/admin/` | merchant panel pages; `panelSetup.ts` holds what only the panel loads |
| `frontend/src/storefront/` | public storefront app (own entry `storefront.html`, own router) |
| `frontend/src/api/generated/` | generated client (do not edit; run `just api-types`) |
| `frontend/src/modules/` | frontend extension point (module folders are git-ignored) |
| `frontend/src/theme/` | White and Black themes: colour scales, roles, component looks, themed layout parts |
| `frontend/e2e/` | Playwright tests (each test creates its own organization) |
| `deploy/` | production images and the Helm chart: `web/` (Caddy + built frontend), `helm/kramio/`, `helm/kind/` (local cluster) |
| `scripts/` | repository tools (release notes check, chart image check) with their tests |
| `docs/` | architecture, extensions, guides, plan |
