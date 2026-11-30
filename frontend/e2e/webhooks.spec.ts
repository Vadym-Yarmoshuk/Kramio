import { expect, test } from '@playwright/test';
import { csrfToken, newOrganization, signIn } from './merchant';

// The local stack allows http:// and Docker addresses (WEBHOOKS_ALLOW_PRIVATE in debug).
// The backend's health URL refuses a POST (4xx), so the attempt is recorded as failed.
const RECEIVER = 'http://backend:8000/api/health/live/';

test('an owner adds a webhook, sends a test event and sees the attempt', async ({ page }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  await newOrganization(page.request, csrf, Date.now().toString(36));

  await page.goto('/organization');
  await page.getByRole('tab', { name: 'Webhooks' }).click();
  await page.getByRole('button', { name: 'New webhook' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Address (URL)' }).fill(RECEIVER);
  await dialog.getByRole('checkbox', { name: /order\.paid/ }).check();
  await dialog.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByRole('textbox', { name: 'Signing secret' })).toHaveValue(/^whsec_/);

  const row = page.getByRole('row', { name: new RegExp(RECEIVER.replaceAll('.', '\\.')) });
  await expect(row).toContainText('order.paid');
  await row.getByRole('button', { name: 'more' }).click();
  await page.getByRole('menuitem', { name: 'Send a test event' }).click();
  await expect(page.getByText('The test event is on its way.')).toBeVisible();

  await row.getByRole('button', { name: 'more' }).click();
  await page.getByRole('menuitem', { name: 'Deliveries' }).click();
  const deliveries = page.getByRole('dialog');
  // The worker makes the first attempt; the receiver refuses POST, so a retry waits.
  await expect(deliveries.getByRole('row', { name: /webhook\.test.*Pending.*1.*4\d\d/ })).toBeVisible({ timeout: 20_000 });
});
