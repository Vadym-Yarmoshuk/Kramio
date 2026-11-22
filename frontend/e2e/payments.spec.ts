import { type APIRequestContext, type Page, expect, test } from '@playwright/test';
import { readTestUser } from './keycloak';

async function signIn(page: Page) {
  const user = readTestUser();
  await page.goto('/');
  await page.getByRole('link', { name: 'Continue with single sign-on' }).click();
  await page.locator('#username').fill(user.email);
  await page.locator('#password').fill(user.password);
  await page.locator('#kc-login').click();
  const onboarding = page.getByRole('heading', { name: 'Create your organization' });
  const panel = page.getByRole('link', { name: 'Products' });
  await expect(onboarding.or(panel)).toBeVisible();
  if (await onboarding.isVisible()) {
    await page.getByLabel('Organization name').fill(`E2E ${Date.now()}`);
    await page.getByRole('button', { name: 'Create organization' }).click();
    await expect(panel).toBeVisible();
  }
}

/** JSON API call in the signed-in merchant's session (cookies of the page). */
async function apiPost<T>(request: APIRequestContext, csrf: string, path: string, data: object): Promise<T> {
  const response = await request.post(path, { data, headers: { 'X-CSRFToken': csrf } });
  expect(response.ok(), `${path}: ${response.status()} ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

test('a buyer pays online and the merchant refunds part of it', async ({ page, browser }) => {
  // Merchant: a store with one product in stock.
  await signIn(page);
  const { csrfToken } = (await (await page.request.get('/api/v1/identity/auth/csrf/')).json()) as { csrfToken: string };
  const suffix = Date.now().toString(36);
  const store = await apiPost<{ id: string }>(page.request, csrfToken, '/api/v1/stores/', {
    name: `E2E shop ${suffix}`,
    status: 'active',
  });
  const product = await apiPost<{ id: string }>(page.request, csrfToken, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E mug ${suffix}`,
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrfToken, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrfToken, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '25.00', currency: 'PLN' });
  const warehouse = await apiPost<{ id: string }>(page.request, csrfToken, '/api/v1/warehouses/', { name: `E2E ${suffix}` });
  await apiPost(page.request, csrfToken, '/api/v1/inventory/adjustments/', {
    warehouse_id: warehouse.id,
    variant_id: variant.id,
    delta: 5,
    reason: 'E2E stock',
  });

  // Buyer (no session): cart, checkout with the online simulator, payment.
  const buyerContext = await browser.newContext();
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  await buyer.getByRole('button', { name: 'Add to cart' }).click();
  await expect(buyer.getByText(`E2E mug ${suffix} added to the cart.`)).toBeVisible();
  await buyer.goto(`/store/${store.id}/checkout`);
  await buyer.getByLabel('Email').fill('buyer@example.com');
  await buyer.getByLabel('First name').fill('Anna');
  await buyer.getByLabel('Last name').fill('Nowak');
  await buyer.getByLabel('Phone').fill('+48 600 000 000');
  await buyer.getByLabel('Street and number').fill('ul. Testowa 1');
  await buyer.getByLabel('Postal code').fill('00-001');
  await buyer.getByLabel('City').fill('Warszawa');
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByLabel('Online payment (test simulator)').check();
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByRole('checkbox').check();
  await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();

  await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
  const orderId = /\/order\/([0-9a-f-]+)/.exec(buyer.url())?.[1] ?? '';
  // Goes through the provider event path: signature-free internal event, dedup, amount check.
  await buyer.getByRole('button', { name: /^Pay / }).click();
  await expect(buyer.getByText('Payment received.')).toBeVisible();
  await buyerContext.close();

  // Merchant: partial refund in the panel.
  await page.goto(`/orders/${orderId}`);
  await expect(page.getByText('Can be refunded: ')).toBeVisible();
  await page.getByRole('button', { name: 'Refund' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Amount').fill('10');
  await dialog.getByLabel('Reason').fill('Damaged box');
  await dialog.getByRole('button', { name: 'Refund' }).click();

  await expect(page.getByText('Refund recorded')).toBeVisible();
  await expect(page.getByText('Partially refunded').first()).toBeVisible();
});
