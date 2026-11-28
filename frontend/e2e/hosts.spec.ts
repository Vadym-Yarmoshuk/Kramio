import { expect, test } from '@playwright/test';
import { signIn, STOREFRONT_URL } from './merchant';

const UNKNOWN_STORE = '/store/00000000-0000-4000-8000-000000000000/';

test('old storefront links on the panel host move to the storefront host', async ({ page }) => {
  await page.goto(UNKNOWN_STORE);

  await expect(page).toHaveURL(`${STOREFRONT_URL}${UNKNOWN_STORE}`);
});

test('the panel session stays on the panel host', async ({ page }) => {
  await signIn(page);
  const sessionCookie = (url?: string) =>
    page
      .context()
      .cookies(url)
      .then((cookies) => cookies.filter((cookie) => /session/i.test(cookie.name)));
  expect(await sessionCookie()).not.toHaveLength(0);

  // The browser does not send the panel's cookies to the storefront host.
  expect(await sessionCookie(STOREFRONT_URL)).toHaveLength(0);

  // The storefront host does not serve the panel API at all.
  await page.goto(`${STOREFRONT_URL}${UNKNOWN_STORE}`);
  const statuses = await page.evaluate(async () =>
    Promise.all(['/api/v1/stores/', '/api/v1/identity/auth/me/', '/admin/'].map(async (path) => (await fetch(path)).status)),
  );
  expect(statuses).toEqual([404, 404, 404]);
});
