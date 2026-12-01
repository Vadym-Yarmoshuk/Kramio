import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the merchant activates products and raises their prices in bulk', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E bulk ${suffix}`, status: 'active' });
  for (const name of ['Bulk A', 'Bulk B']) {
    const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `${name} ${suffix}`, product_type: 'digital' });
    const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `${name}-${suffix}`.replace(' ', '-').toUpperCase() });
    await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '10.00', currency: 'PLN' });
  }

  await page.goto('/products');
  await expect(page.getByText(`Bulk A ${suffix}`)).toBeVisible();
  await page.getByRole('checkbox', { name: 'Select all rows' }).check();
  await expect(page.getByText('2 selected')).toBeVisible();

  await page.getByRole('button', { name: 'Set status' }).click();
  await page.getByRole('menuitem', { name: 'Active' }).click();
  const result = page.getByRole('dialog', { name: 'Bulk change' });
  await expect(result.getByText('2 changed')).toBeVisible();
  await result.getByRole('button', { name: 'Close' }).click();
  await expect(page.getByRole('row', { name: new RegExp(`Bulk A ${suffix}`) }).getByText('Active')).toBeVisible();

  await page.getByRole('checkbox', { name: 'Select all rows' }).check();
  await page.getByRole('button', { name: 'Change prices' }).click();
  const dialog = page.getByRole('dialog', { name: 'Change prices' });
  await dialog.getByRole('textbox', { name: 'Percentage' }).fill('10');
  await dialog.getByRole('button', { name: 'Apply' }).click();
  await expect(page.getByRole('dialog', { name: 'Bulk change' }).getByText('2 changed')).toBeVisible();

  const products = await (await page.request.get(`/api/v1/products/?store_id=${store.id}`)).json() as { results: { id: string }[] };
  const variants = await (await page.request.get(`/api/v1/products/${products.results[0].id}/variants/`)).json() as { prices: { amount: string }[] }[];
  expect(variants[0].prices[0].amount).toBe('11.00');
});
