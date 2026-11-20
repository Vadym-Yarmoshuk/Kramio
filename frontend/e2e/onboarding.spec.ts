import { expect, test } from '@playwright/test';
import { readTestUser } from './keycloak';

test('a new user signs in through Keycloak and creates an organization', async ({ page }) => {
  const user = readTestUser();

  await page.goto('/');
  await page.getByRole('link', { name: 'Continue with single sign-on' }).click();
  await page.locator('#username').fill(user.email);
  await page.locator('#password').fill(user.password);
  await page.locator('#kc-login').click();

  // First login: the user has no organization yet, so the panel shows onboarding.
  await expect(page.getByRole('heading', { name: 'Create your organization' })).toBeVisible();
  await page.getByLabel('Organization name').fill(`E2E ${Date.now()}`);
  await page.getByRole('button', { name: 'Create organization' }).click();

  await expect(page.getByRole('heading', { name: 'Create your organization' })).toBeHidden();
  await expect(page.getByRole('link', { name: 'Products' })).toBeVisible();
});
