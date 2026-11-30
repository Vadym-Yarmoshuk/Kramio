import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { buyerExists, createBuyer, deleteBuyer } from './keycloak';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a buyer downloads their data and deletes the account, also at Keycloak', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E buyer data ${suffix}`, status: 'active' });
  const buyerUser = await createBuyer();

  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await context.newPage();
  try {
    await buyer.goto(`/store/${store.id}/account`);
    await buyer.getByRole('link', { name: 'Sign in' }).first().click();
    await buyer.locator('#username').fill(buyerUser.email);
    await buyer.locator('#password').fill(buyerUser.password);
    await buyer.locator('#kc-login').click();
    await expect(buyer.getByText(buyerUser.email).first()).toBeVisible();

    const downloading = buyer.waitForEvent('download');
    await buyer.getByRole('button', { name: 'Download my data' }).click();
    const data = JSON.parse(await readFile(await (await downloading).path(), 'utf-8')) as { account: { email: string } };
    expect(data.account.email).toBe(buyerUser.email);

    await buyer.getByRole('button', { name: 'Delete my account' }).click();
    await buyer.getByRole('dialog').getByRole('button', { name: 'Delete the account' }).click();
    // Keycloak asks for the password again (a recent sign-in), then to confirm.
    await buyer.locator('#password').fill(buyerUser.password);
    await buyer.locator('#kc-login').click();
    await buyer.getByRole('button', { name: 'Confirm' }).click();
    // Keycloak shows its own result page (there is no session left to come back with).
    await expect(buyer.getByText('User deleted successfully')).toBeVisible();
    await buyer.goto(`/store/${store.id}/account`);
    await expect(buyer.getByRole('link', { name: 'Sign in' }).first()).toBeVisible();
    expect(await buyerExists(buyerUser.id)).toBe(false);
  } finally {
    await context.close();
    await deleteBuyer(buyerUser.id);
  }
});
