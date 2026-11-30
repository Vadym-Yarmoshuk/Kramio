# Buyer accounts

Buyers can still order as guests. With an account they also see their orders in a store,
and the checkout fills in their name and email.

## How it works

- **A separate Keycloak realm** (`kramio-buyers`) holds the buyers. Staff sign in through
  the `commerce-platform` realm; a buyer account can never sign in to the panel.
- **Sign-up and sign-in** happen on Keycloak's pages: "Sign in" in the storefront header,
  or "Create an account" on the account page. Keycloak checks the email address (a link in
  an email) and offers password reset.
- **Buyers are not Django users.** Django keeps a small `BuyerAccount` (Keycloak `sub`,
  email, verified flag, name) and the account ID in the storefront session.
- **One sign-in, data per store.** The same account works in every store on the platform.
  Each store sees only its own orders.
- **Order history** (storefront: account icon, then My account): the store's orders placed
  while signed in and, when Keycloak has verified the email, the orders placed earlier as
  a guest with the same email. Each order opens its order status page.
- **Sign-out** ends the storefront session and the Keycloak session.
- **Saved addresses** (My account → Saved addresses, or "Save this address in my account"
  at checkout): kept per organization, like the orders, at most 20. The default address
  (the first one, or the one chosen) fills the checkout; the buyer can pick another saved
  address or type a new one. The same address is not saved twice.
- **The cart follows the account.** A cart filled while signed in belongs to the account
  and comes back on another device after sign-in. A guest cart in the browser joins the
  account's cart at sign-in (quantities add up). After sign-out the browser shows an empty
  cart: the next person on a shared computer never sees the account's cart, and a second
  buyer signing in on the same browser does not get it either.

## Security

- OpenID Connect authorization code flow with PKCE and a `state` check. The code is
  exchanged server to server; tokens never reach the browser. The ID token stays in the
  server-side session only, for sign-out.
- The session key changes at sign-in. The return path after sign-in must be a storefront
  path (`/store/...`), so the sign-in link cannot send buyers to another site.
- Sign-out needs CSRF. Starting a sign-in is rate limited.

## Setup

Development: `infrastructure/keycloak/kramio-buyers-realm.json` is imported when Keycloak
starts (an existing Keycloak database keeps its realms; restart Keycloak to import a new
one). Emails from Keycloak (address checks, password reset) go to Mailpit
(http://localhost:8025).

Production:

1. Create the realm from the same file with your values: the redirect URI
   `https://<storefront-host>/api/v1/storefront/auth/callback/`, the post-logout redirect
   `https://<storefront-host>/*`, a new client secret and a real SMTP server. Keep
   registration and email verification on.
2. Set `BUYER_ACCOUNTS_ENABLED=1` and `BUYER_OIDC_CLIENT_SECRET`. Optional:
   `BUYER_OIDC_REALM` (default `kramio-buyers`) and `BUYER_OIDC_CLIENT_ID` (default
   `kramio-storefront`). The realm's public URL comes from `OIDC_ISSUER`.

Buyer accounts are off in production until `BUYER_ACCOUNTS_ENABLED=1`; the storefront then
shows no sign-in.

## The buyer's own data

On the account page, under **Your data** (plan U2.13b):

- **Download my data:** a JSON file with the account and, for the store being viewed,
  the saved addresses and the orders.
- **Delete my account:** Kramio deletes the account at once (saved addresses in every
  store, the saved cart) and signs the buyer out. Orders stay with the stores: they are
  the stores' records (invoices, returns), and each store can erase them in the panel
  ([privacy.md](privacy.md)). Then Keycloak asks for the password again and for a
  confirmation, and deletes the sign-in account (application-initiated action
  `delete_account`; Kramio needs no Keycloak admin rights for it). If the buyer cancels at
  Keycloak, the store shows that the sign-in was kept.

This needs, in the buyer realm, the required action **Delete Account** switched on and
the client role `account` → `delete-account` in the realm's default roles. The realm file
has both. An existing realm keeps its settings; switch them on once:

```bash
kcadm.sh update authentication/required-actions/delete_account -r kramio-buyers -s enabled=true
kcadm.sh add-roles -r kramio-buyers --rname default-roles-kramio-buyers \
  --cclientid account --rolename delete-account
```
