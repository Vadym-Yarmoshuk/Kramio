import { expect, request as playwrightRequest, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn } from './merchant';

test('an owner creates an API key, an integration uses it, and revoking it stops it', async ({ page, baseURL }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E keys ${suffix}`, status: 'active' });
  await apiPost(page.request, csrf, '/api/v1/products/', { store_id: store.id, name: `Keyed ${suffix}` });

  await page.goto('/organization');
  await page.getByRole('tab', { name: 'API keys' }).click();
  await page.getByRole('button', { name: 'New API key' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Name' }).fill('ERP');
  await dialog.getByRole('combobox', { name: 'Role' }).click();
  await page.getByRole('option', { name: 'Sales' }).click();
  await dialog.getByRole('button', { name: 'Create' }).click();
  const token = await page.getByRole('textbox', { name: 'Key' }).inputValue();
  expect(token).toMatch(/^kramio_[0-9a-f]{10}_/);

  // A client without the browser's cookies: only the key signs the requests.
  const integration = await playwrightRequest.newContext({ baseURL, extraHTTPHeaders: { Authorization: `Bearer ${token}` } });
  const products = await integration.get('/api/v1/products/');
  expect(products.status()).toBe(200);
  expect(((await products.json()) as { results: { name: string }[] }).results.map((p) => p.name)).toEqual([`Keyed ${suffix}`]);
  // Sales cannot edit the catalog, and no key reaches the administration.
  expect((await integration.post('/api/v1/products/', { data: { store_id: store.id, name: 'x' } })).status()).toBe(403);
  expect((await integration.get('/api/v1/integrations/api-keys/')).status()).toBe(403);

  await expect(page.getByRole('row', { name: /ERP.*Sales.*Active/ })).toBeVisible();
  await page.getByRole('row', { name: /ERP/ }).getByRole('button', { name: 'Revoke the key' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Revoke the key' }).click();
  await expect(page.getByRole('row', { name: /ERP.*Revoked/ })).toBeVisible();
  expect((await integration.get('/api/v1/products/')).status()).toBe(401);
  await integration.dispose();
});
