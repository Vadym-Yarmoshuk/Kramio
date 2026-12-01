# Rebranding

Kramio separates **display names**, which you change for your product, from **technical
identifiers**, which only matter inside your deployment.

## Product name and look

| What | Where |
|---|---|
| Name in the panel, sign-in page and emails | `VITE_APP_NAME` and `DEFAULT_FROM_EMAIL` in `.env` (production: `.env.prod`); Compose passes `VITE_APP_NAME` to the worker as `APP_NAME` for emails to merchants |
| Browser tab title | `frontend/index.html` |
| Logo | `BrandMark` in `frontend/src/brand.tsx` (an inline SVG; replace it with yours) |
| Colours | `frontend/src/theme/tokens.ts` (scales) and `colorSchemes.ts` (White and Black themes); see [theming](theming.md) |
| Fonts | `typography` in `frontend/src/theme/primitives.ts` (Inter is bundled from `@fontsource/inter` in `src/main.tsx`) |
| Texts | `frontend/src/i18n/locales/en.json`, `pl.json` (add languages there and in `src/i18n/index.ts`) |
| Login page title | `displayName` in the Keycloak realm file (first import), or Realm settings in the Keycloak admin console |
| Email texts and layout | `backend/apps/emails/texts.py` (English and Polish) and `templates/emails/message.html`; see [emails](emails.md) |

Each **store** has its own name, logo, colour and tagline, set by merchants in the panel
(Stores → Settings → Branding). Those do not need code changes.

After changing `VITE_*` values, rebuild the frontend (`docker compose up -d frontend`
in development, `--build` in production).

## Technical identifiers

They do not appear in the UI. A fresh installation can rename them; an existing one keeps
its data only if you also migrate it, so leave them unless you start from an empty
database.

| Identifier | Default | Where to change it |
|---|---|---|
| Keycloak realm | `commerce-platform` | Realm file name and `"realm"` in `infrastructure/keycloak/`, `OIDC_ISSUER` (`…/realms/<realm>`); Django reads the realm from the issuer |
| OIDC client | `commerce-platform-bff` | `"clientId"` in the realm file, `OIDC_CLIENT_ID` |
| Docker Compose project | `commerce-platform` | `name:` in `compose.yaml` (new name = new volumes) |
| Database name and user | `commerce` | `POSTGRES_DB`, `POSTGRES_USER` |
| RabbitMQ queues | `commerce.*` | `backend/apps/events/registry.py`, `CELERY_TASK_DEFAULT_QUEUE`, the worker's `-Q` list in `compose.yaml` |
| Object storage bucket | `commerce-private` | `OBJECT_STORAGE_BUCKET` |
| Session cookie | `__Host-commerce_session` | `SESSION_COOKIE_NAME` |
| Python and npm package names | `kramio-backend`, `kramio-frontend` | `pyproject.toml` (then `uv lock`), `frontend/package.json` |

## Trademarks

Do not use "Django" in a product name: it is a trademark of the Django Software
Foundation. "Built with Django" in a description is fine. Check your own name in a
trademark register (for example TMview) before you sell under it.
