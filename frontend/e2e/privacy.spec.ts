import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the owner exports a customer’s data and erases it', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  await apiPost(page.request, csrf, '/api/v1/stores/', { name: `E2E privacy ${suffix}`, status: 'active' });
  const email = `erase-${suffix}@example.com`;
  const customer = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/orders/customers/', { email, first_name: 'Ewa', last_name: `Kowalska ${suffix}` });

  await page.goto(`/customers/${customer.id}`);
  const downloading = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export data' }).click();
  const exported = JSON.parse(await readFile(await (await downloading).path(), 'utf-8')) as { customer: { email: string } };
  expect(exported.customer.email).toBe(email);

  await page.getByRole('button', { name: 'Erase personal data' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('button', { name: 'Erase' })).toBeDisabled();
  await dialog.getByRole('textbox', { name: 'Email' }).fill(email);
  await dialog.getByRole('button', { name: 'Erase' }).click();
  await expect(page.getByText(/Personal data erased on/)).toBeVisible();
  await expect(page.getByText(`Kowalska ${suffix}`)).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Erase personal data' })).toHaveCount(0);
});
