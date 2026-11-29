import { expect, test } from '@playwright/test';
import { createBuyer, deleteBuyer } from './keycloak';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a buyer signs in, sees an earlier guest order and orders with the account', async ({ page, browser }) => {
  // Merchant: a store with a digital product (no stock or address needed).
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E accounts ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E guide ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-GUIDE-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '19.00', currency: 'PLN' });
  const buyerUser = await createBuyer();

  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await context.newPage();
  const order = async (prefilled: boolean) => {
    await buyer.goto(`/store/${store.id}/`);
    await buyer.getByRole('button', { name: 'Add to cart' }).click();
    await expect(buyer.getByText(`E2E guide ${suffix} added to the cart.`)).toBeVisible();
    await buyer.goto(`/store/${store.id}/checkout`);
    if (prefilled) {
      await expect(buyer.getByText(`Signed in as ${buyerUser.email}.`)).toBeVisible();
      await expect(buyer.getByLabel('Email')).toHaveValue(buyerUser.email);
      await expect(buyer.getByLabel('First name')).toHaveValue('Ewa');
    } else {
      await buyer.getByLabel('Email').fill(buyerUser.email);
      await buyer.getByLabel('First name').fill('Ewa');
      await buyer.getByLabel('Last name').fill('Kupiec');
    }
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
    await buyer.getByRole('checkbox', { name: /immediate delivery of the digital products/ }).check();
    await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
    await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
    return /\/order\/([0-9a-f-]+)/.exec(buyer.url())?.[1] ?? '';
  };

  try {
    // As a guest first, with the same email.
    const guestOrderId = await order(false);

    // Sign in through the buyer realm (Keycloak's page) and come back to the account.
    await buyer.goto(`/store/${store.id}/account`);
    await buyer.getByRole('link', { name: 'Sign in' }).first().click();
    await buyer.locator('#username').fill(buyerUser.email);
    await buyer.locator('#password').fill(buyerUser.password);
    await buyer.locator('#kc-login').click();
    await expect(buyer).toHaveURL(new RegExp(`/store/${store.id}/account$`));
    await expect(buyer.getByText(buyerUser.email).first()).toBeVisible();
    const orders = buyer.getByRole('link', { name: /^Order [0-9A-F]+, / });
    await expect(orders).toHaveCount(1);

    // Signed in: the checkout is prefilled and the new order is listed too.
    const accountOrderId = await order(true);
    expect(accountOrderId).not.toBe(guestOrderId);
    await buyer.goto(`/store/${store.id}/account`);
    await expect(orders).toHaveCount(2);
    await orders.first().click();
    await expect(buyer).toHaveURL(new RegExp(`/order/${accountOrderId}#token=`));
    await expect(buyer.getByText('Thank you for your order')).toBeVisible();

    // Sign out ends the session here and at Keycloak.
    await buyer.getByRole('button', { name: 'Account' }).click();
    await buyer.getByRole('menuitem', { name: 'Sign out' }).click();
    await expect(buyer).toHaveURL(new RegExp(`/store/${store.id}/?$`), { timeout: 15_000 });
    await expect(buyer.getByRole('link', { name: 'Sign in' })).toBeVisible();
  } finally {
    await context.close();
    await deleteBuyer(buyerUser.id);
  }
});
