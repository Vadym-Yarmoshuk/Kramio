# Store domains

A store can open on its own domain, for example `shop.example.com`, instead of
`/store/<store-id>/` on the platform's storefront host (plan U3.12).

## For the merchant

1. Open **Stores → the store → Domain** and enter the name (only the name: no `https://`
   and no path). Roles that manage stores (owner, admin, manager) can change it.
2. Add the two DNS records that the panel shows, at the domain provider:

   | Type | Name | Value |
   |---|---|---|
   | TXT | `_kramio.shop.example.com` | the domain's token |
   | CNAME | `shop.example.com` | the platform's storefront host (`CUSTOM_DOMAIN_TARGET`) |

   A bare domain (`example.com`) cannot have a CNAME record. Use A/AAAA records with the
   addresses of the CNAME value; the panel shows them when DNS knows them.
3. Wait, or click **Check now**. The domain becomes **Active** when both records are right.

When the domain is active:

- the storefront answers on it with short paths: `/`, `/product/<slug>`, `/checkout`,
  `/order/<id>`, `/account`;
- every old `/store/<store-id>/...` link moves to the same page on the domain (301);
- emails, payment returns, the order page link, the sitemap and canonical URLs use it;
- the panel's **Open storefront** button opens it.

Removing the domain brings the platform address back at once.

## Checks

| Status | Meaning |
|---|---|
| Waiting for DNS | The records are missing or wrong. The platform checks every 10 minutes for 7 days. |
| Active | The TXT record was found once and the name points at the platform. |
| Checks stopped | 7 days passed without the records. **Check now** starts the checks again. |

- The TXT record proves that the merchant controls the name. Another organization cannot
  take a domain it does not control, even if the name already points at the platform.
- An active domain is checked again every 6 hours. Only its addresses must stay right;
  the TXT record may be removed. After 3 failed checks in a row the domain goes back to
  **Waiting for DNS** and the storefront uses the platform address again.
- Several stores may wait for the same name; the first one with correct records gets it.
- The panel notifies the store managers when a domain becomes active, when its checks stop
  and when it stops pointing at the platform.
- The check compares the addresses of the name with the addresses of
  `CUSTOM_DOMAIN_TARGET`. A proxy in front of the name (for example Cloudflare's orange
  cloud) hides them, so the check fails. Use DNS only for the name.

## Buyer accounts on a domain

Keycloak has one sign-in callback, on the platform's storefront host, and cookies belong to
one host. So the sign-in on a store domain runs like this:

1. **Sign in** on the domain goes to the sign-in on the platform host, then to Keycloak.
2. After the callback the platform host keeps nobody signed in. It sends the browser back
   to the domain with a one-time token (random, 60 seconds, one use, only for that store
   and that domain).
3. The domain exchanges the token for its own session and opens the page the buyer came
   from.

Signing out on the domain ends the Keycloak session too. Deleting the account on the
domain deletes the data at once; Keycloak's confirmation page starts on the platform host
with a one-time token as well, then comes back to the domain.

## How it works

- `ALLOWED_HOSTS` is `"*"`. The first middleware (`HostMiddleware`) checks the host
  instead: the platform's own names (`DJANGO_ALLOWED_HOSTS` plus the hosts of
  `APP_BASE_URL` and `STOREFRONT_BASE_URL`) as before, then the active store domains (a
  lookup cached for a minute, unknown names too). Any other host gets 400, as before.
- A store domain gets its own URLconf (`config/urls_store_domain.py`): the storefront
  pages, the storefront API, `robots.txt` and `sitemap.xml`. The panel, its API, Django
  admin, webhooks and metrics are not there.
- Django adds `<meta name="kramio-store" content="<store-id>">` to the pages of a store
  domain. The storefront app reads it and uses short paths (`storePath()` in
  `frontend/src/storefront/storeAddress.ts`).

## Development

Any name under `.localhost` reaches the development proxy, for example
`http://my-store.localhost:8080`. With `DJANGO_DEBUG=1` such names need no DNS: **Check
now** makes them active at once. Production refuses them.

## Production (Pro)

- Caddy gets certificates for store domains on demand. Before each new name it asks the
  backend: `GET http://backend:8000/api/internal/domains/ask/?domain=<name>` answers 200
  only for an active store domain. The public proxies answer 404 for `/api/internal/`.
- The backend's internal name (`backend`) must be in `DJANGO_ALLOWED_HOSTS`, so Caddy's
  question is not refused.
- `CUSTOM_DOMAIN_TARGET`: the name that merchants point their domains at. Empty: the host
  of `STOREFRONT_BASE_URL`.
- Store domains always use the scheme and port of `STOREFRONT_BASE_URL`.

## Limits

- One domain per store. A second name (for example `www.`) needs a redirect at the
  domain provider.
- Buyer carts and sessions are per host: a cart started on the platform address does not
  move to the domain.
