import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the merchant previews the order confirmation email with the store brand', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', {
    name: `E2E Kawiarnia ${suffix}`,
    status: 'active',
    primary_color: '#0b3d91',
  });

  await page.goto(`/stores/${store.id}?tab=emails`);
  await expect(page.getByText('Subject: Otrzymaliśmy zamówienie 2026/000123')).toBeVisible();
  const email = page.frameLocator('iframe[title="Order confirmation email"]');
  await expect(email.getByText(`Dziękujemy za zamówienie 2026/000123 w sklepie E2E Kawiarnia ${suffix}.`)).toBeVisible();
  await expect(email.getByRole('link', { name: 'Zobacz zamówienie' })).toBeVisible();

  // The dark version comes from the email's own prefers-color-scheme styles.
  const frame = page.locator('iframe[title="Order confirmation email"]');
  await page.getByRole('button', { name: 'Dark' }).click();
  await expect(frame).toHaveCSS('color-scheme', 'dark');
});
