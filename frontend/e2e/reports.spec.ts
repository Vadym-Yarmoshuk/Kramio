import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the sales report shows net, VAT and gross per period, product and payment and exports CSV', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E reports ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `Course ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });
  const sku = `COURSE-${suffix}`.toUpperCase();
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '123.00', currency: 'PLN' });
  // A panel order: 2 x 123.00 gross at the store's 23% VAT, confirmed (drafts are not sales).
  const order = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/orders/', {
    store_id: store.id,
    customer: { email: `report-${suffix}@example.com`, first_name: 'Ewa', last_name: 'Nowak' },
    items: [{ variant_id: variant.id, quantity: 2 }],
  });
  const confirmed = await page.request.patch(`/api/v1/orders/${order.id}/`, { data: { status: 'confirmed' }, headers: { 'X-CSRFToken': csrf } });
  expect(confirmed.ok(), await confirmed.text()).toBe(true);

  await page.goto('/');
  await page.getByRole('link', { name: 'Reports' }).click();
  await expect(page.getByRole('heading', { name: 'Sales reports' })).toBeVisible();
  const totals = (label: string) => page.getByRole('region', { name: label, exact: true });
  await expect(totals('Gross')).toContainText('246.00');
  await expect(totals('VAT')).toContainText('46.00');
  await expect(totals('Net')).toContainText('200.00');

  await page.getByRole('tab', { name: 'Products' }).click();
  await expect(page.getByRole('row', { name: new RegExp(sku) })).toContainText(`Course ${suffix}`);
  await page.getByRole('tab', { name: 'Payments' }).click();
  await expect(page.getByRole('row', { name: /No payment in the system/ })).toContainText('246.00');

  await page.getByRole('button', { name: 'Export CSV' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Separator' }).click();
  await page.getByRole('option', { name: 'Comma' }).click();
  const downloadEvent = page.waitForEvent('download');
  await dialog.getByRole('button', { name: 'Download' }).click();
  const file = await downloadEvent;
  const lines = (await readFile(await file.path(), 'utf-8')).replace(/^﻿/, '').trim().split(/\r?\n/);
  expect(lines[0]).toBe('provider,name,orders,net,vat,gross,refunds,after_refunds,currency');
  expect(lines[1]).toBe(',,1,200.00,46.00,246.00,0.00,246.00,PLN');
});
