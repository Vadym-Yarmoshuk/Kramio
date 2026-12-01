import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('low stock shows up in the notification centre', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E notices ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `Mug ${suffix}` });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `MUG-${suffix}`.toUpperCase() });
  const warehouse = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `E2E ${suffix}` });
  await apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse.id, variant_id: variant.id, delta: 20, reason: 'Delivery' });
  // 20 → 3 available: below the default threshold of 5.
  await apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse.id, variant_id: variant.id, delta: -17, reason: 'Sold elsewhere' });

  await page.goto('/');
  const bell = page.getByRole('button', { name: /Notifications \(1 unread\)/ });
  await expect(async () => {
    await page.reload();
    await expect(bell).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 30_000 }); // the worker turns the event into a notification
  await bell.click();
  const item = page.getByRole('button', { name: new RegExp(`Low stock: Mug ${suffix}`) });
  await expect(item).toContainText('3 left');
  await item.click();
  await expect(page).toHaveURL(/\/inventory$/);
  await expect(page.getByRole('button', { name: /Notifications \(0 unread\)/ })).toBeVisible();
});
