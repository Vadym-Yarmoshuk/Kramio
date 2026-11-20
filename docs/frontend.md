# Frontend

React 19, TypeScript 7, Vite 8, Material UI 9, MUI X Data Grid and Charts (MIT),
React Router 8, TanStack Query 5, i18next. The UI is built on the free MUI templates;
see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Surfaces and routes

One router (`src/app/router.tsx`) serves three surfaces. Every page is loaded lazily, so the
storefront never downloads panel code (Data Grid, charts).

| Path | Surface | Notes |
|---|---|---|
| `/sign-in` | Sign-in | Starts the Keycloak (OIDC) redirect; `?next=` accepts same-site paths only |
| `/`, `/orders`, `/products`, … | Merchant panel | Requires a session; shows onboarding when the user has no organization |
| `/invite#invite=<token>` | Panel | Accepts an organization invitation (also handles legacy `/#invite=`) |
| `/store/:storeId` | Storefront | Catalog, product page, cart drawer |
| `/store/:storeId/checkout` | Storefront | Three-step checkout (MUI Checkout template layout) |
| `/store/:storeId/order/:orderId#token=` | Storefront | Guest order page; the token never reaches server logs |

## Folders

```
src/
  app/            providers (theme, React Query, dialogs, notifications) and router
  api/            fetch wrapper (CSRF, errors) and API types
  session/        signed-in user, organizations, selected store, role permissions
  i18n/           i18next setup and locales (en.json, pl.json)
  layout/         MUI CRUD dashboard layout (adapted)
  theme/          MUI shared theme and dashboard customizations (adapted)
  hooks/          MUI template dialogs and notifications (adapted)
  components/     shared UI: FormDialog, StatusChip, StatCard, LanguageSwitcher, …
  admin/          panel pages (orders, products, inventory, customers, stores, organization)
  storefront/     storefront pages and storefront API hooks
  auth/           sign-in page
```

## Conventions

- **Server state** lives in TanStack Query. Tenant data uses keys that start with
  `['org', organizationId, …]`; switching organization removes them all.
- **Permissions** in `session/permissions.ts` only hide controls. The Django API checks
  every role again.
- **Money** is a decimal string from the API; format it with `utils/format.ts`.
- **Forms** in dialogs use `components/FormDialog`: throw from `onSubmit` to show the
  API error and keep the dialog open.

## Branding

- **The SaaS product** (panel, sign-in): `src/brand.tsx`. Set `VITE_APP_NAME` (Compose passes it to
  the dev server) or replace `BrandMark` with your own logo.
- **Each store** (storefront): logo, brand colour and tagline are edited in the panel under
  Stores → store → Branding. The storefront applies the colour by overriding the theme's CSS
  variables (`--template-palette-primary-*`) on its root element, see `src/storefront/branding.ts`.
  The colour is validated on the server and again in the browser, because MUI writes theme
  values into the stylesheet as they are.

## Translations

All UI text goes through `t('key')`. Run `npm run i18n:check` to verify that every locale
has the same keys as `en.json` and that every key used in `src/` exists. Polish uses the
plural forms `_one`, `_few`, `_many`, `_other`.

To add a language: copy `src/i18n/locales/en.json`, translate it, register it in
`src/i18n/index.ts` (`resources`, `LANGUAGES`, `MUI_LOCALES`). MUI components and the
Data Grid get their own built-in translations from the `MUI_LOCALES` entry.

Known limitation: error messages from the API are in English.

## Add a panel page

1. Create `src/admin/pages/MyPage.tsx` and wrap it in `PageContainer`.
2. Add a lazy route in `src/app/router.tsx`.
3. Add a sidebar entry in `useNavigation()` in `src/admin/AdminLayout.tsx`.
4. Add the translation keys to every locale and run `npm run i18n:check`.

## Development notes

- The Compose service runs the Vite dev server; nginx proxies it at <http://localhost:8080>.
- `VITE_USE_POLLING=1` (default in `compose.yaml`) makes Vite poll for file changes,
  because Docker Desktop on Windows and macOS does not forward file events from bind mounts.
- After changing `package.json`, restart the container (`docker compose restart frontend`): it
  runs `npm ci` on start, and the `node_modules` volume does not see new packages otherwise.
- Type-check and build in the container:
  `docker compose run --rm --no-deps frontend sh -c "npx tsc -b && npm run i18n:check && npm run build"`.
