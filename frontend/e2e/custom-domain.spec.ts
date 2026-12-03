import { expect, test } from '@playwright/test';
import { createBuyer, deleteBuyer } from './keycloak';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

// Plan U3.12. In development a name under .localhost needs no DNS: the browser sends it to
// this computer, the development proxy passes it to Django, and Django treats it as found.
test('a store moves to its own domain, old links follow it and buyers sign in there', async ({ page, browser }) => {
  test.setTimeout(90_000);
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E domain ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string; slug: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `Beans ${suffix}`,
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `BEANS-${suffix}`.toUpperCase() });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '29.00', currency: 'PLN' });
  const hostname = `e2e-${suffix}.localhost`;
  const domainUrl = `${new URL(STOREFRONT_URL).protocol}//${hostname}:${new URL(STOREFRONT_URL).port || '80'}`;

  // The merchant connects the domain: DNS records first, then the check.
  await page.goto(`/stores/${store.id}?tab=domain`);
  await page.getByRole('textbox', { name: 'Domain' }).fill(hostname.toUpperCase());
  await page.getByRole('button', { name: 'Connect domain' }).click();
  await expect(page.getByText('Waiting for DNS')).toBeVisible();
  const records = page.getByRole('table', { name: /Add these DNS records/ });
  await expect(records.getByRole('row', { name: new RegExp(`TXT _kramio\\.${hostname}`) })).toBeVisible();
  await page.getByRole('button', { name: 'Check now' }).click();
  await expect(page.getByText('Active', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: `${domainUrl}/` })).toBeVisible();

  const buyerUser = await createBuyer();
  const context = await browser.newContext();
  const buyer = await context.newPage();
  try {
    // An old link on the platform address opens the same page on the domain.
    await buyer.goto(`${STOREFRONT_URL}/store/${store.id}/product/${product.slug}`);
    await expect(buyer).toHaveURL(`${domainUrl}/product/${product.slug}`);
    await expect(buyer.getByRole('heading', { name: `Beans ${suffix}` })).toBeVisible();

    // Links inside the store keep the short paths.
    await buyer.getByRole('link', { name: `E2E domain ${suffix}` }).first().click();
    await expect(buyer).toHaveURL(`${domainUrl}/`);
    await buyer.getByRole('link', { name: `Beans ${suffix}` }).first().click();
    await expect(buyer).toHaveURL(`${domainUrl}/product/${product.slug}`);

    // Sign-in runs on the platform host (Keycloak's callback) and comes back signed in.
    await buyer.getByRole('link', { name: 'Sign in' }).click();
    await buyer.locator('#username').fill(buyerUser.email);
    await buyer.locator('#password').fill(buyerUser.password);
    await buyer.locator('#kc-login').click();
    await expect(buyer).toHaveURL(`${domainUrl}/product/${product.slug}`);
    await expect(buyer.getByRole('button', { name: 'Account' })).toBeVisible();
  } finally {
    await context.close();
    await deleteBuyer(buyerUser.id);
  }
});
