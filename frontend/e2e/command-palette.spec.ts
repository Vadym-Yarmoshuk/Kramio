import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('Ctrl+K finds a product despite a typo and opens a page of the panel', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E palette ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `Kawa Etiopia ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });

  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Search (Ctrl+K)' })).toBeVisible(); // session loaded
  await page.keyboard.press('Control+k');
  const input = page.getByRole('combobox', { name: 'Search the panel' });
  await expect(input).toBeFocused();
  await input.fill('kawa etiopa');
  await expect(page.getByRole('option', { name: new RegExp(`Kawa Etiopia ${suffix}`) })).toBeVisible();
  await page.getByRole('option', { name: new RegExp(`Kawa Etiopia ${suffix}`) }).click();
  await expect(page).toHaveURL(new RegExp(`/products/${product.id}`));

  // Pages of the menu, from the header button, with the keyboard.
  await page.getByRole('button', { name: 'Search (Ctrl+K)' }).click();
  await page.getByRole('combobox', { name: 'Search the panel' }).fill('inventory');
  await expect(page.getByRole('option', { name: 'Inventory' })).toBeVisible();
  await page.keyboard.press('Enter'); // the first option is highlighted
  await expect(page).toHaveURL(/\/inventory$/);
  await expect(page.getByRole('dialog')).toHaveCount(0);

  // Esc closes the window.
  await page.keyboard.press('Control+k');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
