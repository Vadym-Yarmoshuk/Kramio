import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

const FILE_CONTENT = 'Kramio e2e guide: digital delivery works.';

test('a buyer pays for a digital product and downloads the file', async ({ page, browser }) => {
  // Merchant: a digital product with one file, limited to 2 downloads.
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', {
    name: `E2E books ${suffix}`,
    status: 'active',
  });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E guide ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-PDF-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '19.00', currency: 'PLN' });
  const upload = await page.request.post(`/api/v1/products/${product.id}/digital-assets/`, {
    headers: { 'X-CSRFToken': csrf },
    multipart: {
      file: { name: 'guide.txt', mimeType: 'text/plain', buffer: Buffer.from(FILE_CONTENT) },
      name: 'Guide (TXT)',
      download_limit: '2',
    },
  });
  expect(upload.status(), await upload.text()).toBe(201);

  // The merchant sees the file on the product's Files tab.
  await page.goto(`/products/${product.id}`);
  await page.getByRole('tab', { name: 'Files' }).click();
  await expect(page.getByText('Guide (TXT)')).toBeVisible();
  await expect(page.getByText('2 downloads', { exact: true })).toBeVisible();

  // Buyer: digital-only checkout needs no address or shipping method.
  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  await buyer.getByRole('button', { name: 'Add to cart' }).click();
  await expect(buyer.getByText(`E2E guide ${suffix} added to the cart.`)).toBeVisible();
  await buyer.goto(`/store/${store.id}/checkout`);
  await buyer.getByLabel('Email').fill('reader@example.com');
  await buyer.getByLabel('First name').fill('Jan');
  await buyer.getByLabel('Last name').fill('Kowalski');
  await expect(buyer.getByLabel('Street and number')).toHaveCount(0);
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByLabel('Online payment (test simulator)').check();
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
  // Digital products: the order needs the consent to immediate delivery (EU consumer law).
  const order = buyer.getByRole('button', { name: /Order with obligation to pay/ });
  await expect(order).toBeDisabled();
  await buyer.getByRole('checkbox', { name: /immediate delivery of the digital products/ }).check();
  await expect(order).toBeEnabled();
  await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
  await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
  const orderId = /\/order\/([0-9a-f-]+)/.exec(buyer.url())?.[1] ?? '';

  await buyer.getByRole('button', { name: /^Pay / }).click();
  await expect(buyer.getByText('Payment received.')).toBeVisible();
  // Granted by the order.paid handler through the outbox; the page checks again until it appears.
  await expect(buyer.getByText('Your downloads')).toBeVisible({ timeout: 30_000 });
  await expect(buyer.getByText('2 downloads left')).toBeVisible();

  const downloadEvent = buyer.waitForEvent('download');
  await buyer.getByRole('button', { name: 'Download' }).click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe('guide.txt');
  expect(await readFile(await download.path(), 'utf-8')).toBe(FILE_CONTENT);
  await expect(buyer.getByText('1 download left')).toBeVisible();
  await buyerContext.close();

  // Merchant: the order shows the delivery and its counter.
  await page.goto(`/orders/${orderId}`);
  await expect(page.getByText('Digital delivery', { exact: true })).toBeVisible();
  await expect(page.getByText(/Consent to immediate digital delivery/)).toBeVisible();
  await expect(page.getByText('1 of 2 downloads used', { exact: false })).toBeVisible();
});
