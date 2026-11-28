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

test('product pages carry metadata for search engines and link previews', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E seo ${suffix}`, status: 'active' });
  await apiPost(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: 'Oolong tea',
    product_type: 'digital',
    status: 'active',
    description: 'Roasted oolong from Taiwan.',
  });

  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await buyerContext.newPage();
  // A full page load: Django serves storefront.html with this page's metadata.
  await buyer.goto(`/store/${store.id}/product/oolong-tea`);
  const title = `Oolong tea – E2E seo ${suffix}`;
  await expect(buyer.locator('meta[property="og:title"]')).toHaveAttribute('content', title);
  await expect(buyer.locator('meta[name="description"]')).toHaveAttribute('content', 'Roasted oolong from Taiwan.');
  const jsonLd = JSON.parse((await buyer.locator('script[type="application/ld+json"]').textContent()) ?? '{}') as Record<string, unknown>;
  expect(jsonLd).toMatchObject({ '@type': 'Product', name: 'Oolong tea' });
  // The app starts on top of it and keeps the same tab title.
  await expect(buyer.getByRole('heading', { name: 'Oolong tea' })).toBeVisible();
  await expect(buyer).toHaveTitle(title);

  const robots = await buyer.goto('/robots.txt');
  expect(await robots?.text()).toContain('Sitemap:');
  await buyerContext.close();
});
