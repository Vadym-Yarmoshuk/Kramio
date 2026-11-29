import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a paid order gets an invoice the buyer can download, and a refund gets a correction', async ({ page, browser }) => {
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E invoices ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E report ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-REPORT-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '123.00', currency: 'PLN' });

  // Merchant: the seller on the invoices, in the store settings.
  await page.goto(`/stores/${store.id}?tab=invoices`);
  await page.getByRole('textbox', { name: 'Seller (company name)' }).fill('E2E Sp. z o.o.');
  await page.getByRole('textbox', { name: 'Address' }).fill('ul. Testowa 1\n00-001 Warszawa');
  await page.getByRole('textbox', { name: 'Tax ID (NIP)' }).fill('5260250274');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Changes saved.')).toBeVisible();

  // Buyer: asks for an invoice and pays online.
  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL, acceptDownloads: true });
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  await buyer.getByRole('button', { name: 'Add to cart' }).click();
  await expect(buyer.getByText(`E2E report ${suffix} added to the cart.`)).toBeVisible();
  await buyer.goto(`/store/${store.id}/checkout`);
  await buyer.getByLabel('Email').fill('company@example.com');
  await buyer.getByLabel('First name').fill('Jan');
  await buyer.getByLabel('Last name').fill('Kowalski');
  await buyer.getByRole('checkbox', { name: 'I need a VAT invoice' }).check();
  await buyer.getByRole('textbox', { name: /NIP/ }).fill('123-456-32-18');
  await buyer.getByLabel('Street and number').fill('ul. Kupiecka 2');
  await buyer.getByLabel('Postal code').fill('00-002');
  await buyer.getByLabel('City').fill('Warszawa');
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByLabel('Online payment (test simulator)').check();
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
  await buyer.getByRole('checkbox', { name: /immediate delivery of the digital products/ }).check();
  await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
  await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
  const orderId = /\/order\/([0-9a-f-]+)/.exec(buyer.url())?.[1] ?? '';
  await buyer.getByRole('button', { name: /^Pay / }).click();
  await expect(buyer.getByText('Payment received.')).toBeVisible();

  // The worker issues the invoice after the payment (outbox); reload until it is there.
  const download = buyer.getByRole('button', { name: /^Download invoice FV\/1\/\d{4}$/ });
  await expect(async () => {
    await buyer.reload();
    await expect(download).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  const downloadEvent = buyer.waitForEvent('download');
  await download.click();
  const file = await downloadEvent;
  expect(file.suggestedFilename()).toMatch(/^FV-1-\d{4}\.pdf$/);
  expect((await readFile(await file.path())).subarray(0, 4).toString()).toBe('%PDF');
  await buyerContext.close();

  // Merchant: the order shows the invoice and its PDF.
  await page.goto(`/orders/${orderId}`);
  await expect(page.getByText(/^FV\/1\/\d{4}, issued /)).toBeVisible();
  const pdf = await page.request.get(`/api/v1/orders/${orderId}/invoice/pdf/`);
  expect(pdf.headers()['content-type']).toBe('application/pdf');

  // Merchant: a partial refund gets a correction invoice (worker, outbox).
  await page.getByRole('button', { name: 'Refund' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText(/^This order has invoice FV\/1\/\d{4}\. After the refund succeeds/)).toBeVisible();
  await dialog.getByLabel('Amount').fill('23');
  await dialog.getByLabel('Reason').fill('Late delivery');
  await dialog.getByRole('button', { name: 'Refund' }).click();
  await expect(page.getByText('Refund recorded')).toBeVisible();
  const correction = page.getByText(/^Correction KOR\/1\/\d{4}, .*23\.00/);
  await expect(async () => {
    await page.reload();
    await expect(correction).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  const link = page.getByRole('link', { name: /^Download correction KOR\/1\/\d{4}$/ });
  const correctionPdf = await page.request.get((await link.getAttribute('href')) ?? '');
  expect(correctionPdf.headers()['content-type']).toBe('application/pdf');
  expect((await correctionPdf.body()).subarray(0, 4).toString()).toBe('%PDF');
});
