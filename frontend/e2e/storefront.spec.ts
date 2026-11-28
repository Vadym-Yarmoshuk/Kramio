import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('buyers search the catalog and filter it by category', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E search ${suffix}`, status: 'active' });
  const tea = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/categories/', { store_id: store.id, name: 'Tea' });
  for (const [name, category] of [
    ['Green tea', tea.id],
    ['Black tea', tea.id],
    ['Steel kettle', null],
  ] as const) {
    await apiPost(page.request, csrf, '/api/v1/products/', {
      store_id: store.id,
      name,
      product_type: 'digital', // always available, no stock needed
      status: 'active',
      category_ids: category ? [category] : [],
    });
  }

  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  const titles = buyer.getByRole('link', { name: /tea|kettle/i });
  await expect(titles).toHaveCount(3);

  await buyer.getByRole('textbox', { name: 'Search products' }).fill('kettle');
  await expect(buyer).toHaveURL(/[?&]q=kettle/);
  await expect(titles).toHaveCount(1);
  await expect(buyer.getByRole('link', { name: 'Steel kettle' })).toBeVisible();

  await buyer.getByRole('textbox', { name: 'Search products' }).fill('');
  await buyer.getByRole('button', { name: 'Tea' }).click();
  await expect(buyer).toHaveURL(/[?&]category=tea/);
  await expect(titles).toHaveCount(2);

  await buyer.getByRole('textbox', { name: 'Search products' }).fill('green');
  await expect(titles).toHaveCount(1);
  await buyer.getByRole('textbox', { name: 'Search products' }).fill('nothing-like-this');
  await expect(buyer.getByText('No products match your search.')).toBeVisible();
  await buyerContext.close();
});
