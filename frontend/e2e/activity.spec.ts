import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the owner sees who renamed a product in the activity log', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E activity ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `Cup ${suffix}` });
  const renamed = await page.request.patch(`/api/v1/products/${product.id}/`, { data: { name: `Big cup ${suffix}` }, headers: { 'X-CSRFToken': csrf } });
  expect(renamed.ok()).toBe(true);

  await page.goto('/organization');
  await page.getByRole('tab', { name: 'Activity' }).click();
  await expect(page.getByRole('row', { name: new RegExp(`Changed.*catalog\\.product.*name: Cup ${suffix} → Big cup ${suffix}`) })).toBeVisible();
  await expect(page.getByRole('row', { name: new RegExp(`Created.*catalog\\.product.*Cup ${suffix}`) })).toBeVisible();

  // The type filter narrows the list to stores.
  await page.getByRole('combobox', { name: 'Type' }).click();
  await page.getByRole('option', { name: 'stores.store' }).click();
  await expect(page.getByRole('row', { name: /Created.*stores\.store/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /catalog\.product/ })).toHaveCount(0);
});
