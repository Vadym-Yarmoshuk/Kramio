import { createHmac } from 'node:crypto';
import { type Locator, type Page, expect, test } from '@playwright/test';
import { createMerchant, deleteMerchant, type TestUser } from './keycloak';
import { apiPost, csrfToken, signIn } from './merchant';

/** RFC 6238 code (Keycloak's default policy: SHA-1, 6 digits, 30 seconds). */
function totp(secret: string, at: number): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  // Base32 has only ASCII letters and digits, so splitting by UTF-16 unit is exact.
  const bits = secret
    .replace(/[\s=]/g, '')
    .toUpperCase()
    .split('')
    .map((char) => alphabet.indexOf(char).toString(2).padStart(5, '0'))
    .join('');
  const key = Buffer.from(bits.match(/.{8}/g)?.map((byte) => parseInt(byte, 2)) ?? []);
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30_000)));
  const hash = createHmac('sha1', key).update(counter).digest();
  const offset = hash[hash.length - 1] & 0xf;
  return ((hash.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).toString().padStart(6, '0');
}

/** Keycloak's password page; with `prompt=login` the username can be filled in already. */
async function enterPassword(page: Page, user: TestUser) {
  await expect(page.locator('#password')).toBeVisible();
  const username = page.locator('#username');
  if ((await username.isVisible()) && (await username.isEditable())) await username.fill(user.email);
  await page.locator('#password').fill(user.password);
  await page.locator('#kc-login').click();
}

/** Keycloak may ask for the password again before a setup action (its re-authentication rule). */
async function confirmPasswordIfAsked(page: Page, user: TestUser, setupPage: Locator) {
  await expect(page.locator('#password').or(setupPage).first()).toBeVisible();
  if (await page.locator('#password').isVisible()) await enterPassword(page, user);
  await expect(setupPage).toBeVisible();
}

const users: TestUser[] = [];
test.afterAll(async () => {
  await Promise.all(users.map((user) => deleteMerchant(user.id)));
});

test('an owner requires two-step verification and a new member sets up a passkey', async ({ page, browser }) => {
  const owner = await createMerchant();
  const member = await createMerchant();
  users.push(owner, member);

  // The owner signs in with a password only, so the rule cannot be turned on yet.
  await signIn(page, owner);
  await page.goto('/organization');
  await page.getByRole('tab', { name: 'Security' }).click();
  const rule = page.getByRole('switch', { name: 'Require two-step verification for all members' });
  await expect(rule).toBeDisabled();

  // Authenticator app: Keycloak's setup page, then a fresh sign-in with the code.
  await page.getByRole('link', { name: 'Set up an authenticator app' }).click();
  const unableToScan = page.getByRole('link', { name: 'Unable to scan?' });
  await confirmPasswordIfAsked(page, owner, unableToScan);
  await unableToScan.click();
  const secret = (await page.locator('#kc-totp-secret-key').innerText()).trim();
  await page.locator('#totp').fill(totp(secret, Date.now()));
  await page.locator('#saveTOTPBtn').click();
  await enterPassword(page, owner);
  // Keycloak refuses a code twice; the next period's code is accepted (look-ahead window).
  await page.locator('#otp').fill(totp(secret, Date.now() + 30_000));
  await page.locator('#kc-login').click();

  await page.getByRole('tab', { name: 'Security' }).click();
  await expect(page.getByText('This session used two-step verification.')).toBeVisible();
  await rule.click();
  await expect(rule).toBeChecked();
  await expect(page.getByText('Two-step verification is now required.')).toBeVisible();

  const csrf = await csrfToken(page);
  const session = await (await page.request.get('/api/v1/identity/auth/organizations/')).json() as { selected_organization_id: string };
  const invitation = await apiPost<{ invitation_url: string }>(
    page.request,
    csrf,
    `/api/v1/organizations/${session.selected_organization_id}/invitations/`,
    { email: member.email, role: 'viewer' },
  );

  // The member joins with a password only and sees the setup page instead of the panel.
  const context = await browser.newContext();
  const memberPage = await context.newPage();
  await memberPage.goto(invitation.invitation_url);
  await memberPage.getByRole('link', { name: 'Continue with single sign-on' }).click();
  await enterPassword(memberPage, member);
  await memberPage.getByRole('button', { name: 'Continue' }).click();
  await expect(memberPage.getByRole('heading', { name: 'Two-step verification required' })).toBeVisible();
  const blocked = await memberPage.request.get('/api/v1/stores/');
  expect(blocked.status()).toBe(403);

  // A passkey from Chromium's virtual authenticator, then a fresh sign-in with it.
  const cdp = await context.newCDPSession(memberPage);
  await cdp.send('WebAuthn.enable');
  await cdp.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2',
      transport: 'internal',
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
  memberPage.on('dialog', (dialog) => void dialog.accept('E2E passkey'));
  await memberPage.getByRole('link', { name: 'Set up a security key or passkey' }).click();
  await confirmPasswordIfAsked(memberPage, member, memberPage.locator('#registerWebAuthn'));
  await memberPage.locator('#registerWebAuthn').click();
  await enterPassword(memberPage, member);
  await memberPage.locator('#authenticateWebAuthnButton').click();

  await expect(memberPage.getByRole('link', { name: 'Products' })).toBeVisible();
  await expect(memberPage.getByRole('heading', { name: 'Two-step verification required' })).toHaveCount(0);
  expect((await memberPage.request.get('/api/v1/stores/')).status()).toBe(200);
  await context.close();
});
