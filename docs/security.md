# Security

How Kramio protects data, what was reviewed before publication, and the limits you should
know. Report a vulnerability privately, as described in the
[security policy](../.github/SECURITY.md), not in a public issue.

## Model

| Area | Protection |
|---|---|
| Buyer sign-in | A separate Keycloak realm (`kramio-buyers`): buyers can never sign in to the panel. Code flow + PKCE + `state`, code exchanged server to server, session key changed at sign-in, return path limited to `/store/...`, CSRF on sign-out, rate-limited start. Buyers are not Django users. Guest orders show in an account only with a verified email. Saved addresses are per buyer and per organization. An account's cart is never shown to a guest or another buyer on the same browser. |
| Sign-in | Keycloak (OIDC code flow + PKCE + nonce). Django is the client (BFF): tokens never reach the browser; the session cookie is HttpOnly, `Secure` and `__Host-` in production. Sessions last 12 hours (`SESSION_COOKIE_AGE`). Sign-out also ends the Keycloak session (RP-initiated logout). An organization can require two-step verification (authenticator app, security key or passkey): the session's ID token `amr` claim is checked on every request of that organization ([guide](guides/two-factor.md)). |
| Account linking | By `(issuer, subject)`; a sign-in with an email that belongs to another account is refused. Only verified emails. |
| Tenancy | The server selects the organization; every query uses `for_tenant()`; membership is re-checked on every request. A test calls every panel endpoint with another organization's IDs. |
| Roles | Capabilities per role (`tenancy/capabilities.py`); owners cannot be invited; only owners manage admins; nobody edits their own membership. |
| CSRF | On every unsafe request, panel and storefront. |
| CORS | None: the API serves only its own origin. |
| Guest access | Cart: HttpOnly cookie, only its SHA-256 hash is stored. Order page: an HMAC token in the URL fragment (never sent to servers), compared in constant time. |
| Payments | Provider signatures checked; each event applied once; amount and currency checked; refunds limited by the paid amount under a row lock. The test simulator is refused when `CHECKOUT_FAKE_PAYMENTS` is off. |
| Shipping | Carrier webhooks are verified by the carrier's adapter and change only that carrier's shipments; each tracking event is applied once. Pickup points are checked at the carrier before the order is placed; the point search is rate limited (`RATE_LIMIT_PICKUP_POINTS`). Carrier calls never run inside a database transaction. The test carrier exists only with `SHIPPING_FAKE_CARRIER=1`. |
| Files | Private bucket; uploads checked for type and size; images re-encoded without EXIF/GPS; digital files only through 5-minute signed links with download limits, served as `attachment` with `nosniff`. |
| Abuse limits | Rate limits (Valkey) on checkout, cart, sensitive guest endpoints and invitations; at most `INVITATIONS_PER_DAY` (50) invitations per organization per day; at most `CHECKOUT_MAX_UNITS_PER_ORDER` (50) items per order; daily purge of unused guest carts. |
| Error reports | Off without `SENTRY_DSN`. When on, events carry no cookies, request bodies, user details, IP addresses, local variables, SQL parameters or query string values, and only a short list of harmless headers (the SDK's data collection settings, then `before_send` checks every event again). |
| Configuration | With `DJANGO_DEBUG=0` Django refuses to start without `DJANGO_SECRET_KEY` or with the public development defaults (database password, OIDC secret, storage key, broker URL). API docs are staff-only in production. |
| Headers | Development (Nginx): `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`. Production (Pro, Caddy): the same plus HSTS and a strict Content-Security-Policy for the app (`script-src 'self'`; styles allow inline for MUI). Fonts are bundled, so no third party receives visitors' IP addresses. |

## Review before publication (2026-11-23)

- **Code review** (independent, all modules, Core and Pro): no high-severity issue. Fixed:
  sign-out left the Keycloak session active (shared-device risk); the Keycloak admin
  password reached the application containers in production (now only for the demo);
  production accepted development defaults; the simulator webhook accepted events when
  disabled and failed with 500 on non-UTF-8 bodies; invitations had no rate or daily
  limit; plan limits could be bypassed by restoring archived products or suspended
  members; unused guest carts were never deleted; one order could reserve all stock;
  uploaded images kept EXIF data (GPS); provider error messages reached merchants.
  Every fix has a test that fails when the fix is removed.
- **Dependencies:** `npm audit` and the OSV database for every package in `uv.lock`: no
  known vulnerabilities. Dependabot keeps checking weekly.
- **Secrets:** pattern scan of both repositories, including the full history: no keys or
  `.env` files (only fake values in tests). Run a dedicated scanner such as gitleaks before
  making a repository public.
- **Backups (Pro):** a backup was restored into an emptied database with the documented
  steps; the record counts matched and the application worked.

## Known limits

- **One Stripe account for all stores (Pro).** Store payments go to the platform's Stripe
  account, so the operator carries refunds, chargebacks and the related regulation for
  every merchant. Stripe Connect (an account per merchant) is planned for v2.
- **Keycloak changes reach Django at the next sign-in.** A user disabled in Keycloak keeps
  the current Django session until it ends (at most `SESSION_COOKIE_AGE`). Suspend the
  membership in Kramio to cut access at once.
- **No bot protection** (CAPTCHA) on checkout; rate limits and the item cap reduce, but do
  not prevent, stock being held by fake unpaid orders. Shorter bank-transfer due dates
  release stock sooner.
- **No PostgreSQL Row-Level Security.** Tenant isolation is enforced in the application and
  covered by tests.
- The development stack (`compose.yaml`) is not hardened for the internet; see
  [the deployment guide](guides/deployment.md).
