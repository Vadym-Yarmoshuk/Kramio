# Two-step verification

An organization can require two-step verification from all its members. A member then
signs in with a password and a second step: an authenticator app (a 6-digit code), a
security key or a passkey.

## Turn the rule on

Panel → Organization → **Security** (owners and admins):

- **Your sign-in** shows if this session used a second step. If not, set one up there.
- **Require two-step verification for all members** turns the rule on or off.

You can turn the rule on only from a session that used a second step. Then the rule
cannot lock you out. To turn it off, you also need such a session, because the rule
already applies to you. The activity log records each change.

## What members see

A member who signed in with a password only sees the page "Two-step verification
required" instead of the panel. The page has three buttons:

- **Set up an authenticator app**: Keycloak shows a QR code. The member scans it and
  types a code.
- **Set up a security key or passkey**: the browser registers the key, or a passkey on
  the phone or computer.
- **Sign in again**: for a member who already has a second step.

Keycloak can ask for the password before a setup step. After the setup, Keycloak asks
for the password and the new second step again: only a sign-in that used it counts.

The rule applies to one organization. A member's other organizations work as before.
Organization API keys are not affected: they are not people and have no sign-in.

The panel API answers `403` with `"code": "two_factor_required"` while the session has no
second step. This applies to every endpoint of the organization, also to the members and
invitations endpoints.

## How it works

- Keycloak's sign-in flow `kramio browser` asks for the password, then for the second step
  when the user has one. Each step adds a value to the ID token's `amr` claim: `pwd`
  (password), `otp` (authenticator app) and `hwk` (security key or passkey).
- Django keeps the verified ID token in the session. A session used a second step when
  `amr` has `otp` or `hwk` (`backend/apps/identity/two_factor.py`).
- `current_tenant()` refuses the request when the organization requires a second step and
  the session did not use one (`backend/apps/tenancy/context.py`).
- Setup uses Keycloak's application-initiated actions `CONFIGURE_TOTP` and
  `webauthn-register` (`/api/v1/identity/auth/login/?setup=otp|webauthn`). A new sign-in
  uses `prompt=login` (`?reauth=1`).
- The maximum age of each `amr` reference is 10 hours (`default.reference.maxAge`), the
  length of Keycloak's default single sign-on session.

## Existing realms

A new realm gets the flow and the `amr` claim from
`infrastructure/keycloak/commerce-platform-realm.json`. Keycloak imports this file only
when the realm does not exist. For an existing realm, run the script once:

```bash
docker compose exec keycloak bash /opt/keycloak/data/import/enable-two-factor.sh
```

Arguments (optional): the realm and the panel client ID (defaults: `commerce-platform`
and `commerce-platform-bff`). The script makes the flow the realm's browser flow and adds
the `amr` mapper to the client. It does nothing when the realm already uses the flow.

## Limits

- Members who sign in with Google or Microsoft (`kc_idp_hint`) skip Keycloak's password
  form, so their sign-in has no `otp` or `hwk`. In an organization with the rule, they
  must sign in with a password and a second step.
- A passkey counts as a second step after the password. Sign-in with a passkey only
  (without a password) is not part of this flow.
- Recovery codes are not on. A member who loses the second step asks a Keycloak
  administrator to remove it (Users → the user → Credentials).
