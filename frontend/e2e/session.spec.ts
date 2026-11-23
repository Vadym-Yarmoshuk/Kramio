import { expect, test } from '@playwright/test';
import { signIn } from './merchant';

test('signing out also ends the Keycloak session', async ({ page }) => {
  await signIn(page);
  await page.getByRole('button', { name: /account|user|profile/i }).first().click();
  await page.getByRole('menuitem', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/sign-in$/);

  // On a shared device, the next person must see the login form, not the previous account.
  await page.getByRole('link', { name: 'Continue with single sign-on' }).click();
  await expect(page.locator('#username')).toBeVisible();
});
