import { expect, test } from '@playwright/test';
import { STOREFRONT_URL } from './merchant';

test('the API health endpoint answers through Nginx', async ({ request }) => {
  const response = await request.get('/api/health/');
  expect(response.ok()).toBe(true);
});

test('the merchant panel sends an anonymous visitor to the sign-in page', async ({ page }) => {
  await page.goto('/orders');

  await expect(page).toHaveURL(/\/sign-in\?next=%2Forders$/);
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
});

test('single sign-on opens the Keycloak login form', async ({ page }) => {
  await page.goto('/sign-in');
  await page.getByRole('link', { name: 'Continue with single sign-on' }).click();

  await expect(page).toHaveURL(/\/realms\/commerce-platform\/protocol\/openid-connect\/auth/);
  await expect(page.locator('#username')).toBeVisible();
});

test('the storefront reports an unknown store', async ({ page }) => {
  await page.goto(`${STOREFRONT_URL}/store/00000000-0000-4000-8000-000000000000/`);

  await expect(page.getByRole('alert')).toBeVisible();
});
