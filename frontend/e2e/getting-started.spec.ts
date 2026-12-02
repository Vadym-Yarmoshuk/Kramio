import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('the getting-started checklist follows the store setup and can be hidden', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E start ${suffix}`, status: 'active' });

  await page.goto('/');
  const checklist = page.getByRole('region', { name: 'Getting started' });
  // The payment step depends on the installed gateways (a Pro module may add one).
  await expect(checklist).toContainText(/\d of 6 steps done/);
  const step = (title: string) => checklist.getByRole('listitem').filter({ hasText: title });
  await expect(step('Make the store active').getByRole('img', { name: 'Done' })).toBeVisible();
  await expect(step('Set your delivery methods').getByRole('img', { name: 'To do' })).toBeVisible();
  const terms = step('Add a link to your terms');
  await expect(terms.getByRole('img', { name: 'To do' })).toBeVisible();

  await checklist.getByRole('link', { name: 'Delivery methods' }).click();
  await expect(page).toHaveURL(new RegExp(`/stores/${store.id}\\?tab=shipping$`));

  const response = await page.request.patch(`/api/v1/stores/${store.id}/checkout-settings/`, {
    data: { terms_url: 'https://example.com/terms' },
    headers: { 'X-CSRFToken': csrf },
  });
  expect(response.ok(), await response.text()).toBe(true);
  await page.goto('/');
  await expect(terms.getByRole('img', { name: 'Done' })).toBeVisible();

  await checklist.getByRole('button', { name: 'Hide' }).click();
  await expect(checklist).toBeHidden();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  await expect(checklist).toBeHidden();
});
