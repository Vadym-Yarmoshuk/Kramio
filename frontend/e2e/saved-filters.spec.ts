import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('a member saves the order filters and applies them later', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  await apiPost(page.request, csrf, '/api/v1/stores/', { name: `E2E filters ${suffix}`, status: 'active' });

  await page.goto('/orders?status=cancelled');
  await page.getByRole('button', { name: 'Saved filters' }).click();
  await page.getByRole('menuitem', { name: 'Save current filters…' }).click();
  const dialog = page.getByRole('dialog', { name: 'Save current filters…' });
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Cancelled orders');
  await dialog.getByRole('checkbox', { name: 'Share with the team' }).check();
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Filters saved.')).toBeVisible();

  await page.goto('/orders');
  await page.getByRole('button', { name: 'Saved filters' }).click();
  await expect(page.getByRole('menuitem', { name: /Cancelled orders/ }).getByText('Team')).toBeVisible();
  await page.getByRole('menuitem', { name: /Cancelled orders/ }).click();
  await expect(page).toHaveURL(/[?&]status=cancelled/);

  await page.getByRole('button', { name: 'Saved filters' }).click();
  await page.getByRole('button', { name: 'Delete Cancelled orders' }).click();
  await expect(page.getByRole('menuitem', { name: /Cancelled orders/ })).toHaveCount(0);
});
