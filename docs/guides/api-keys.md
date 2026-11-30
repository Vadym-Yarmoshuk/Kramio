# API keys for integrations

An API key lets another system (an ERP, a wholesaler, a script) use the panel API of one
organization without a browser session.

## Create a key

Panel → Organization → **API keys** → New API key (owners and admins):

- **Name:** the system that uses the key.
- **Role:** Manager, Sales, Warehouse, Accountant or Viewer. The key can do what a member
  with this role can do (the table is in `backend/apps/tenancy/capabilities.py`). A key
  never has the Owner or Admin role.
- **Expires:** optional. The key stops working after this day.

The key (`kramio_<prefix>_<secret>`) is shown **once**. Copy it to the other system at
once. Kramio stores only a SHA-256 hash of it; nobody can show the key again. If you lose
it, create a new key and revoke the old one.

## Use a key

Send it in the `Authorization` header:

```bash
curl -H "Authorization: Bearer $KRAMIO_API_KEY" https://panel.example.com/api/v1/products/
```

- Requests with a key need no CSRF token and no session.
- The organization comes from the key. A key never reaches another organization.
- Rate limits apply to each key separately (`THROTTLE_USER`).
- The OpenAPI schema (`/api/docs/`) lists the endpoints; the security scheme is `apiKey`.

What a key cannot reach, whatever its role:

- members, invitations, organizations and API keys;
- the session endpoints (`/api/v1/identity/`), the storefront and provider webhooks;
- module endpoints that turn keys off (for example billing).

## Answers

| Status | Meaning |
|---|---|
| 401 | The key is unknown, wrong, expired or revoked, or the organization is not active. |
| 403 | The key's role does not allow the action, or keys cannot use this endpoint. |
| 429 | Too many requests; see `Retry-After`. |

## Revoke a key

Panel → Organization → API keys → **Revoke the key**. The key stops working at once. You
cannot undo this. The list keeps revoked keys, with the last use, for the history.

## How it works

- Each key is a technical member of the organization (a user with no password and no
  sign-in, `api-key-<prefix>@api-keys.invalid`). So the role checks, the tenant
  isolation and fields such as "created by" work as for people. The member list does not
  show these technical members, and their role cannot change.
- Changes made with a key show this technical user as the author, for example in stock
  movements.
- Code: `backend/apps/integrations` (`keys.py`, `authentication.py`).
