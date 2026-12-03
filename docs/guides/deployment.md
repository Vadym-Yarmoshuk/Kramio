# Deployment

The Core's `compose.yaml` is a **development** stack: Django `runserver`, Vite dev server,
Keycloak in `start-dev` mode, admin ports on localhost. Do not expose it to the internet.

## Options

1. **Kramio Pro production stack** (`deploy/` in the Pro repository): one domain behind
   Caddy with automatic TLS, gunicorn, the frontend as static files, Keycloak in production
   mode, closed admin consoles, memory limits, health checks and daily database backups.
   Tested with about 2.3 GB of memory in use; a 4 GB server is enough for a small shop or
   the demo.
2. **Kubernetes** with the Core's Helm chart (`deploy/helm/kramio`): the backend, worker,
   beat and migration Job, Caddy with automatic TLS as the only public entrance, and
   optionally PostgreSQL, RabbitMQ, Valkey, S3 storage and Keycloak in the cluster or
   managed services. Restricted Pod Security, NetworkPolicy, `helm test`. See
   [Kubernetes](kubernetes.md).
3. **Your own setup** with the Core's production pieces:
   - `backend/Dockerfile` target `prod`: gunicorn, non-root user. CI publishes it as
     `ghcr.io/<owner>/kramio-backend:<version>`, scanned and with an SBOM (see
     [releases and images](releasing.md)), so the server does not have to build it. Run
     `migrate` and `collectstatic` on start; serve `/static/` from `STATIC_ROOT`.
   - `deploy/web/Dockerfile` (published as `ghcr.io/<owner>/kramio-web`): Caddy with the
     built apps and `deploy/web/Caddyfile`, which does everything in the next point. Set
     `DOMAIN`, `SHOP_DOMAIN`, `ACME_EMAIL`, `BACKEND_ADDRESS` and `KEYCLOAK_ADDRESS`.
   - Or `npm run build` in `frontend/`: two apps as static files. Use two hosts, for
     example `app.<domain>` and `shop.<domain>`:
     - panel host: serve `index.html` for unknown paths; proxy `/api/` and `/admin/`;
     - storefront host: serve `storefront.html` for unknown paths; proxy only
       `/api/v1/storefront/`, `/api/v1/payments/webhooks/` and `/api/health/`, and send
       `/store/*`, `/robots.txt` and `/sitemap.xml` to Django (pages with metadata for
       search engines). Set `STOREFRONT_HTML_URL` to where Django can read the built
       `storefront.html` (an internal URL or a file path).
     The panel session cookie then never reaches the storefront. One host still works:
     leave `STOREFRONT_BASE_URL` unset and serve `storefront.html` for `/store/` paths.
   - Keycloak in production mode with your realm (redirect URI
     `https://<panel-host>/api/v1/identity/auth/oidc/callback/`, a new client secret).
   - Settings: `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `APP_BASE_URL` (panel) and
     `STOREFRONT_BASE_URL` (storefront; their hosts are allowed automatically, next to
     `DJANGO_ALLOWED_HOSTS`; store domains are checked by `HostMiddleware`, see
     [Store domains](custom-domains.md)), `DJANGO_SECURE_PROXY=1` and `DJANGO_CSRF_TRUSTED_ORIGINS` with both
     origins behind a TLS proxy, `TRUSTED_PROXY_COUNT`, SMTP (`EMAIL_*`), and never
     `CHECKOUT_FAKE_PAYMENTS=1` or `SHIPPING_FAKE_CARRIER=1`.
   - Error reporting (optional): `SENTRY_DSN` of a Sentry project or a compatible
     service such as GlitchTip. Optional: `SENTRY_ENVIRONMENT` (default `production`),
     `SENTRY_RELEASE` (default `kramio@<version>`), `SENTRY_TRACES_SAMPLE_RATE`
     (default 0, no performance tracing). Unhandled errors in requests and Celery tasks
     and `ERROR` log lines are reported with the request ID; cookies, request bodies,
     user details, query string values and all but a few harmless headers are removed
     first.
   - Buyer accounts (optional): the `kramio-buyers` realm and `BUYER_ACCOUNTS_ENABLED=1`
     with `BUYER_OIDC_CLIENT_SECRET` (see [buyer accounts](buyer-accounts.md)).
   - Celery worker (queues `commerce.default,commerce.outbox,commerce.notifications`) and
     one Celery Beat.
   - Back up PostgreSQL (both the app and the Keycloak database) and the object storage.

## After an update

Migrations run on start. If the update adds or changes image renditions
(`PRODUCT_IMAGE_WIDTHS`), make them for existing images once:
`python manage.py make_image_renditions` (safe to run again; until then the originals are
served).

## Before going live

- Replace every development credential and the realm's client secret.
- Review the [checkout defaults](checkout-defaults.md) with an accountant and a lawyer.
- Run the test suite and a security scan against your deployment.
