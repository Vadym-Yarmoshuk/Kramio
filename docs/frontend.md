# Frontend

React 19, TypeScript 7, Vite 8, Material UI 9, MUI X Data Grid and Charts (MIT),
React Router 8, TanStack Query 5, i18next. The UI is built on the free MUI templates;
see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Two apps, one codebase

The frontend builds two apps that share the theme, translations, API client and
components:

| App | Entry | Host (development) | Router |
|---|---|---|---|
| Merchant panel | `index.html` → `src/main.tsx` | http://localhost:8080 | `src/app/router.tsx` |
| Public storefront | `storefront.html` → `src/storefront/main.tsx` | http://shop.localhost:8080 | `src/storefront/router.tsx` |

Why two hosts: cookies belong to one host, so the panel session never reaches the
storefront, and each app can have its own Content-Security-Policy. The storefront loads
no panel code: Data Grid, charts and their theme overrides and texts come only from
`src/admin/panelSetup.ts`. `npm run bundle:check` (after `npm run build`; in CI and
`just test`) fails when a storefront chunk includes panel code.

In development, Nginx sends `X-Kramio-App: storefront` for the storefront host, and a small
Vite plugin (`vite.config.ts`) answers page requests there with `storefront.html`. On the
storefront host, Nginx serves only `/api/v1/storefront/`, payment webhooks and health
checks; the panel API and Django admin return 404. Old `/store/…` links on the panel host
redirect to the storefront host. Browsers resolve `*.localhost` to this computer; other
tools (curl, Node) need `127.0.0.1 shop.localhost` in the hosts file or a `Host` header.

Every page is loaded lazily (`src/app/lazyPage.ts`), so each page is its own chunk.

### Storefront pages for search engines

Search engines and link previews (Facebook, Slack, messengers) read the HTML without
running the app. So on the storefront host, Django serves `/store/…` pages
(`backend/apps/seo`): it loads the built `storefront.html` (`STOREFRONT_HTML_URL`: the Vite
dev server in development, an internal static site in production) and adds the page's
title, description, canonical URL, Open Graph tags and JSON-LD (`Product` with offers, or
`WebSite` for the store home). Checkout and order pages get `noindex`. Merchant text is
escaped, including inside JSON-LD. The app then starts as usual and keeps the same tab title
(`useStoreTitle`). `/robots.txt` and `/sitemap.xml` (one sitemap per active store) come from
Django too; on the panel host `robots.txt` blocks search engines.

## Storybook

`just storybook` starts a component catalogue on http://localhost:6006 (Docker, profile
`tools`). The toolbar switches the White and Black themes and the language. Stories use
the app's own providers (`AppProviders` with the panel's extras), so they look like the app.

- Theme stories live in `src/theme/stories/`: colour roles, typography, MUI components
  as the theme styles them, and the themed layout parts.
- Component stories sit next to their component as `*.stories.tsx` (for example
  `StatusChip`, `StatCard`, `ProductCard`, the brand logo). Outside `src/theme/` they follow
  the same rule as pages: no colours in `sx`.
- Stories never call the API. Give components their data through props.
- CI runs `npm run build-storybook`, so a story that does not compile fails the build.
  Storybook's telemetry is off.

## Routes

| Path | App | Notes |
|---|---|---|
| `/sign-in` | Panel | Starts the Keycloak (OIDC) redirect; `?next=` accepts same-site paths only |
| `/`, `/orders`, `/products`, … | Panel | Requires a session; shows onboarding when the user has no organization |
| `/invite#invite=<token>` | Panel | Accepts an organization invitation (also handles legacy `/#invite=`) |
| `/store/:storeId` | Storefront | Catalog, product page, cart drawer |
| `/store/:storeId/checkout` | Storefront | Three-step checkout (MUI Checkout template layout) |
| `/store/:storeId/order/:orderId#token=` | Storefront | Guest order page; the token never reaches server logs |

The panel links to a store with `store.storefront_url` from the API (built from
`STOREFRONT_BASE_URL`), so the frontend never hard-codes the storefront host.

## Folders

```
src/
  app/            shared start-up (bootstrap, providers) and the panel router
  api/            fetch wrapper (CSRF, errors) and API types
  session/        signed-in user, organizations, selected store, role permissions
  i18n/           i18next setup and locales (en.json, pl.json)
  layout/         MUI CRUD dashboard layout (adapted)
  theme/          White and Black themes (see docs/guides/theming.md)
  hooks/          MUI template dialogs and notifications (adapted)
  components/     shared UI: FormDialog, StatusChip, StatCard, LanguageSwitcher, …
  admin/          panel pages (orders, products, inventory, customers, stores, organization)
                  and panelSetup.ts (what only the panel loads)
  storefront/     storefront app: entry, router, pages and storefront API hooks
  auth/           sign-in page
```

## Conventions

- **Server state** lives in TanStack Query. Tenant data uses keys that start with
  `['org', organizationId, …]`; switching organization removes them all.
- **Permissions** in `session/permissions.ts` only hide controls. The Django API checks
  every role again.
- **Money** is a decimal string from the API; format it with `utils/format.ts`.
- **Product images** have WebP renditions (320, 640, 1280 px). Never use an image URL as
  it is: use `imageUrl(url, width)` for a fixed size, or `imageSrcSet(url)` with `sizes`
  (`utils/images.ts`). The server sends the original when no rendition fits.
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
