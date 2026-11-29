import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a merchant creates a discount code and a buyer pays less with it', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E discounts ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E course ${suffix}`,
    product_type: 'digital', // no stock or address needed
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-COURSE-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '40.00', currency: 'PLN' });

  // Merchant: a 25% code with one use, created in the store settings.
  await page.goto(`/stores/${store.id}?tab=discounts`);
  await page.getByRole('button', { name: 'New discount code' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Code' }).fill('e2e-quarter');
  await dialog.getByRole('spinbutton', { name: 'Percent' }).fill('25');
  await dialog.getByRole('spinbutton', { name: 'Total uses' }).fill('1');
  await dialog.getByRole('button', { name: 'Save' }).click();
  const row = page.getByRole('row', { name: /E2E-QUARTER/ });
  await expect(row).toContainText('25% off');
  await expect(row).toContainText('0 / 1');

  // Buyer: a wrong code is refused; the right one in lower case lowers the total.
  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  await buyer.getByRole('button', { name: 'Add to cart' }).click();
  await expect(buyer.getByText(`E2E course ${suffix} added to the cart.`)).toBeVisible();
  await buyer.goto(`/store/${store.id}/checkout`);
  const summary = buyer.getByRole('heading', { level: 4 }).first();
  await expect(summary).toHaveText(/40\.00/);
  const code = buyer.getByRole('textbox', { name: 'Discount code' }).first();
  await code.fill('WRONG');
  await buyer.getByRole('button', { name: 'Apply' }).first().click();
  await expect(buyer.getByText('This discount code is not valid.').first()).toBeVisible();
  await code.fill('e2e-quarter');
  await buyer.getByRole('button', { name: 'Apply' }).first().click();
  await expect(summary).toHaveText(/30\.00/);

  await buyer.getByLabel('Email').fill('saver@example.com');
  await buyer.getByLabel('First name').fill('Ewa');
  await buyer.getByLabel('Last name').fill('Nowak');
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByLabel('Online payment (test simulator)').check();
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
  await buyer.getByRole('checkbox', { name: /immediate delivery of the digital products/ }).check();
  await buyer.getByRole('button', { name: /Order with obligation to pay .*30\.00/ }).click();
  await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
  await expect(buyer.getByText('Discount: E2E-QUARTER')).toBeVisible();
  await buyerContext.close();

  // The merchant sees the use; the one-use code is now used up.
  await page.reload();
  await expect(page.getByRole('row', { name: /E2E-QUARTER/ })).toContainText('1 / 1');
});
