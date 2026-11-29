import { expect, type Page, test } from '@playwright/test';
import { createBuyer, deleteBuyer } from './keycloak';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

async function buyerSignIn(buyer: Page, storeId: string, email: string, password: string) {
  await buyer.goto(`/store/${storeId}/account`);
  await buyer.getByRole('link', { name: 'Sign in' }).first().click();
  await buyer.locator('#username').fill(email);
  await buyer.locator('#password').fill(password);
  await buyer.locator('#kc-login').click();
  await expect(buyer).toHaveURL(new RegExp(`/store/${storeId}/account$`));
}

test('the cart and a saved address stay with the buyer account', async ({ page, browser }) => {
  // Merchant: a store with one physical product in stock.
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E addresses ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `E2E vase ${suffix}`, status: 'active' });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `E2E-VASE-${suffix}`.toUpperCase() });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '40.00', currency: 'PLN' });
  const warehouse = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `E2E ${suffix}` });
  await apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse.id, variant_id: variant.id, delta: 5, reason: 'E2E stock' });
  const account = await createBuyer();

  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await context.newPage();
  try {
    // Signed in, the buyer puts the vase in the cart and signs out: the cart goes with the account.
    await buyerSignIn(buyer, store.id, account.email, account.password);
    await buyer.goto(`/store/${store.id}/`);
    await buyer.getByRole('button', { name: 'Add to cart' }).click();
    await expect(buyer.getByText(`E2E vase ${suffix} added to the cart.`)).toBeVisible();
    await buyer.getByRole('button', { name: 'Account' }).click();
    await buyer.getByRole('menuitem', { name: 'Sign out' }).click();
    await expect(buyer.getByRole('link', { name: 'Sign in' })).toBeVisible({ timeout: 15_000 });
    await buyer.goto(`/store/${store.id}/checkout`);
    await expect(buyer).toHaveURL(new RegExp(`/store/${store.id}/?$`)); // empty cart: back to the shop

    // Signed in again, the cart is back; the checkout saves the delivery address.
    await buyerSignIn(buyer, store.id, account.email, account.password);
    await buyer.goto(`/store/${store.id}/checkout`);
    await expect(buyer.getByText(`E2E vase ${suffix}`).first()).toBeVisible();
    await buyer.getByLabel('Phone').fill('+48 600 222 333');
    await buyer.getByLabel('Street and number').fill('ul. Ogrodowa 7');
    await buyer.getByLabel('Postal code').fill('00-950');
    await buyer.getByLabel('City').fill('Warszawa');
    await expect(buyer.getByRole('checkbox', { name: 'Save this address in my account' })).toBeChecked();
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
    await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
    await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);

    // The account lists the address; the next checkout is filled with it.
    await buyer.goto(`/store/${store.id}/account`);
    await expect(buyer.getByText('ul. Ogrodowa 7, 00-950 Warszawa')).toBeVisible();
    await expect(buyer.getByText('Default', { exact: true })).toBeVisible();
    await buyer.goto(`/store/${store.id}/`);
    await buyer.getByRole('button', { name: 'Add to cart' }).click();
    await buyer.goto(`/store/${store.id}/checkout`);
    await expect(buyer.getByLabel('Street and number')).toHaveValue('ul. Ogrodowa 7');
    await expect(buyer.getByLabel('Phone')).toHaveValue('+48 600 222 333');
    await expect(buyer.getByRole('button', { name: 'Next' })).toBeEnabled();
  } finally {
    await context.close();
    await deleteBuyer(account.id);
  }
});
