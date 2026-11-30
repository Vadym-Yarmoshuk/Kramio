import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the merchant checks and imports products from CSV, exports them, and sees the history', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  await apiPost(page.request, csrf, '/api/v1/stores/', { name: `E2E csv ${suffix}`, status: 'active' });
  const sku = `MUG-${suffix}`.toUpperCase();
  const name = `Kubek żółty ${suffix}`;
  // Excel with Polish settings: semicolons and decimal commas.
  const file = (price: string) => ({
    name: 'products.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(`sku;product_name;product_status;price.PLN\n${sku};${name};active;"19,90"\n${sku}-B;${name};active;${price}\n`),
  });

  await page.goto('/products');
  await page.getByRole('button', { name: 'Import CSV' }).click();
  const dialog = page.getByRole('dialog');

  // A bad price: the check shows the row and nothing can be imported.
  await dialog.locator('input[type=file]').setInputFiles(file('abc'));
  await dialog.getByRole('button', { name: 'Check file' }).click();
  const errors = dialog.getByRole('table', { name: 'Errors in the file' });
  await expect(errors.getByRole('row', { name: /3 price\.PLN/ })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Import', exact: true })).toBeDisabled();

  // The corrected file passes the check and is imported.
  await dialog.locator('input[type=file]').setInputFiles(file('21,00'));
  await dialog.getByRole('button', { name: 'Check file' }).click();
  await expect(dialog.getByText('new products: 1')).toBeVisible();
  await dialog.getByRole('button', { name: 'Import', exact: true }).click();
  await expect(page.getByText('Import done. Rows: 2.')).toBeVisible();
  await expect(page.getByRole('gridcell', { name })).toBeVisible();

  // Export with commas: the same SKUs and prices with a decimal point.
  await page.getByRole('button', { name: 'Export CSV' }).click();
  const exportDialog = page.getByRole('dialog');
  await exportDialog.getByRole('combobox', { name: 'Separator' }).click();
  await page.getByRole('option', { name: 'Comma' }).click();
  const downloading = page.waitForEvent('download');
  await exportDialog.getByRole('button', { name: 'Download' }).click();
  const content = await readFile(await (await downloading).path(), 'utf-8');
  expect(content).toContain(`${sku},`);
  expect(content).toContain('19.90');
  expect(content).toContain(name);

  // The owner sees both operations in the history.
  await page.goto('/organization');
  await page.getByRole('tab', { name: 'Import and export history' }).click();
  await expect(page.getByRole('row', { name: /Export.*Products/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /Import.*Products.*products\.csv/ })).toBeVisible();
});
