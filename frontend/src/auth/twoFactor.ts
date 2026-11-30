/** Sign-in links for two-step verification (plan U2.14). */

const LOGIN = '/api/v1/identity/auth/login/';

export type SecondFactor = 'otp' | 'webauthn';

/** Sign in again; Keycloak asks for the password and then the code, key or passkey. */
export function reauthUrl(next: string): string {
  return `${LOGIN}?${new URLSearchParams({ reauth: '1', next }).toString()}`;
}

/**
 * Set up an authenticator app or a security key / passkey in Keycloak, then sign in
 * again with it: only a sign-in that used the second factor counts.
 */
export function setupUrl(factor: SecondFactor, next: string): string {
  return `${LOGIN}?${new URLSearchParams({ setup: factor, next: reauthUrl(next) }).toString()}`;
}
