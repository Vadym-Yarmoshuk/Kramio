# Deployment

The Core's `compose.yaml` is a **development** stack: Django `runserver`, Vite dev server,
Keycloak in `start-dev` mode, admin ports on localhost. Do not expose it to the internet.

## Options

1. **Kramio Pro production stack** (`deploy/` in the Pro repository): one domain behind
   Caddy with automatic TLS, gunicorn, the frontend as static files, Keycloak in production
   mode, closed admin consoles, memory limits, health checks and daily database backups.
   Tested with about 2.3 GB of memory in use; a 4 GB server is enough for a small shop or
   the demo.
2. **Your own setup** with the Core's production pieces:
   - `backend/Dockerfile` target `prod`: gunicorn, non-root user. Run `migrate` and
     `collectstatic` on start; serve `/static/` from `STATIC_ROOT`.
   - `npm run build` in `frontend/` gives static files; serve `index.html` for unknown
     paths (single-page app).
   - Keycloak in production mode with your realm (redirect URI
     `https://<domain>/api/v1/identity/auth/oidc/callback/`, a new client secret).
   - Settings: `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
     `APP_BASE_URL`, `DJANGO_SECURE_PROXY=1` and `DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>`
     behind a TLS proxy, `TRUSTED_PROXY_COUNT`, SMTP (`EMAIL_*`), and never
     `CHECKOUT_FAKE_PAYMENTS=1`.
   - Celery worker (queues `commerce.default,commerce.outbox,commerce.notifications`) and
     one Celery Beat.
   - Back up PostgreSQL (both the app and the Keycloak database) and the object storage.

## Before going live

- Replace every development credential and the realm's client secret.
- Review the [checkout defaults](checkout-defaults.md) with an accountant and a lawyer.
- Run the test suite and a security scan against your deployment.
