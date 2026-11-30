import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('the merchant defines sizes; shoppers filter by them and pick a variant with buttons', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E sizes ${suffix}`, status: 'active' });

  // Merchant: the Size attribute with three values, in the store settings.
  await page.goto(`/stores/${store.id}?tab=attributes`);
  await page.getByRole('button', { name: 'New attribute' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('textbox', { name: 'Name' }).fill('Size');
  await dialog.getByRole('textbox', { name: 'Code' }).fill('size');
  for (const [index, value] of ['S', 'M', 'L'].entries()) {
    await dialog.getByRole('button', { name: 'Add a value' }).click();
    await dialog.getByRole('textbox', { name: `Value ${index + 1}` }).fill(value);
  }
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('row', { name: /Size.*S, M, L/ })).toBeVisible();

  // Two shirts (digital, so no stock is needed): one in S and M, one in L only.
  const shirt = async (name: string, sizes: string[]) => {
    const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
      store_id: store.id,
      name: `${name} ${suffix}`,
      product_type: 'digital',
      status: 'active',
    });
    for (const size of sizes) {
      const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
        sku: `${name}-${size}-${suffix}`.toUpperCase(),
        attributes: { size: size.toLowerCase() }, // the store's spelling is kept: "m" becomes "M"
      });
      await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '60.00', currency: 'PLN' });
    }
  };
  await shirt('Striped', ['S', 'M']);
  await shirt('Plain', ['L']);

  // Shopper: the Size filter narrows the list; the product page picks variants by size.
  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const shopper = await context.newPage();
  await shopper.goto(`/store/${store.id}/`);
  await expect(shopper.getByText(`Striped ${suffix}`)).toBeVisible();
  await expect(shopper.getByText(`Plain ${suffix}`)).toBeVisible();
  await shopper.getByRole('button', { name: 'L (1)' }).click();
  await expect(shopper).toHaveURL(/attr\.size=L/);
  await expect(shopper.getByText(`Plain ${suffix}`)).toBeVisible();
  await expect(shopper.getByText(`Striped ${suffix}`)).toBeHidden();
  await shopper.getByRole('button', { name: 'Clear filters' }).click();
  await expect(shopper.getByText(`Striped ${suffix}`)).toBeVisible();

  await shopper.goto(`/store/${store.id}/product/striped-${suffix}`);
  const sizes = shopper.getByRole('group', { name: 'Choose Size' });
  await expect(sizes.getByRole('button', { name: 'S' })).toHaveAttribute('aria-pressed', 'true');
  await sizes.getByRole('button', { name: 'M' }).click();
  await expect(sizes.getByRole('button', { name: 'M' })).toHaveAttribute('aria-pressed', 'true');
  await shopper.getByRole('button', { name: 'Add to cart' }).click();
  await expect(shopper.getByText(`Striped ${suffix} added to the cart.`)).toBeVisible();
  // The browser resolves shop.localhost; Node does not, so the cart is read from the page.
  const cart = await shopper.evaluate(
    async (url) => (await (await fetch(url, { credentials: 'same-origin' })).json()) as { items: { sku: string }[] },
    `/api/v1/storefront/stores/${store.id}/cart/`,
  );
  expect(cart.items.map((item) => item.sku)).toEqual([`STRIPED-M-${suffix}`.toUpperCase()]);
  await context.close();
});
