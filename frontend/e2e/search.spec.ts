import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('buyers find products despite typos and Polish letters, and sort them by price', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E sort ${suffix}`, status: 'active' });
  for (const [name, sku, price] of [
    ['Kawa Etiopia', 'ET', '39.00'],
    ['Kawa Kolumbia', 'KO', '49.00'],
    ['Żółta herbata', 'HE', '19.00'],
  ] as const) {
    const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
      store_id: store.id,
      name,
      product_type: 'digital', // always available, no stock needed
      status: 'active',
    });
    const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
      sku: `E2E-${sku}-${suffix}`.toUpperCase(),
    });
    await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: price, currency: 'PLN' });
  }

  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await context.newPage();
  await buyer.goto(`/store/${store.id}/`);
  const titles = buyer.getByRole('link', { name: /kawa|herbata/i });
  await expect(titles).toHaveCount(3);

  const search = buyer.getByRole('textbox', { name: 'Search products' });
  await search.fill('kawa etiopa');
  await expect(titles.first()).toHaveAccessibleName(/Kawa Etiopia/);
  await search.fill('zolta');
  await expect(titles).toHaveCount(1);
  await expect(buyer.getByRole('link', { name: 'Żółta herbata' })).toBeVisible();

  await search.fill('');
  await expect(titles).toHaveCount(3);
  await buyer.getByRole('combobox', { name: 'Sort by' }).click();
  await buyer.getByRole('option', { name: 'Price: high to low' }).click();
  await expect(buyer).toHaveURL(/[?&]sort=price_desc/);
  await expect(titles.first()).toHaveAccessibleName(/Kawa Kolumbia/);
  await expect(titles.last()).toHaveAccessibleName(/Żółta herbata/);
  await context.close();
});
