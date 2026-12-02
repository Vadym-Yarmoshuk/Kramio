import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('an order is split over warehouses by priority and skips a warehouse that does not sell', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E stock ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `Kettle ${suffix}`, status: 'active' });
  const sku = `KETTLE-${suffix}`.toUpperCase();
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '89.00', currency: 'PLN' });
  const main = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `Main ${suffix}`, priority: 10 });
  const backup = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `Backup ${suffix}`, priority: 20 });
  const stock = (warehouse: string, delta: number) =>
    apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse, variant_id: variant.id, delta, reason: 'Delivery' });
  await stock(main.id, 2);
  await stock(backup.id, 3);

  // The merchant adds a returns warehouse that does not sell, first in priority.
  await page.goto('/inventory');
  await page.getByRole('tab', { name: 'Warehouses' }).click();
  await page.getByRole('button', { name: 'New warehouse' }).click();
  const dialog = page.getByRole('dialog', { name: 'New warehouse' });
  await dialog.getByRole('textbox', { name: 'Name' }).fill(`Returns ${suffix}`);
  await dialog.getByRole('textbox', { name: 'Priority' }).fill('1');
  await dialog.getByRole('switch', { name: 'Sells' }).uncheck();
  await dialog.getByRole('button', { name: 'Save' }).click();
  const returnsRow = page.getByRole('row', { name: new RegExp(`Returns ${suffix}`) });
  await expect(returnsRow).toContainText('No');
  const warehouses = (await (await page.request.get('/api/v1/warehouses/')).json()) as { id: string; name: string }[];
  const returns = warehouses.find((warehouse) => warehouse.name === `Returns ${suffix}`);
  await stock(returns!.id, 10);

  // 4 kettles: 2 from Main, 2 from Backup; the returns warehouse is never used.
  const order = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/orders/', {
    store_id: store.id,
    customer: { email: `stock-${suffix}@example.com`, first_name: 'Ewa', last_name: 'Nowak' },
    items: [{ variant_id: variant.id, quantity: 4 }],
  });
  const confirmed = await page.request.patch(`/api/v1/orders/${order.id}/`, { data: { status: 'confirmed' }, headers: { 'X-CSRFToken': csrf } });
  expect(confirmed.ok(), await confirmed.text()).toBe(true);
  await page.goto(`/orders/${order.id}`);
  const pickList = page.getByRole('region', { name: 'Pick list per warehouse' });
  await expect(pickList).toContainText(`Main ${suffix}: ${sku} × 2`);
  await expect(pickList).toContainText(`Backup ${suffix}: ${sku} × 2`);
  await expect(pickList).not.toContainText('Returns');

  // Owners set how long a panel order holds stock.
  await page.goto('/organization');
  await page.getByRole('tab', { name: 'Orders' }).click();
  await page.getByRole('textbox', { name: 'Reservation period (days)' }).fill('7');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Settings saved.')).toBeVisible();
});
