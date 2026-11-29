import { expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a buyer picks a parcel locker and the merchant ships the order with the test carrier', async ({ page, browser }) => {
  // Merchant: a store with one product in stock.
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E parcels ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `E2E lamp ${suffix}`,
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, {
    sku: `E2E-LAMP-${suffix}`.toUpperCase(),
  });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '80.00', currency: 'PLN' });
  const warehouse = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `E2E ${suffix}` });
  await apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse.id, variant_id: variant.id, delta: 3, reason: 'E2E stock' });

  // Merchant: the parcel locker method uses the test carrier.
  await page.goto(`/stores/${store.id}?tab=shipping`);
  await page.getByRole('row', { name: /Parcel locker/ }).getByRole('button', { name: 'Edit' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Carrier' }).click();
  await page.getByRole('option', { name: 'Test carrier (simulator)' }).click();
  await expect(dialog.getByRole('combobox', { name: 'Service' })).toHaveText('Parcel locker');
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByRole('row', { name: /Test carrier \(simulator\): Parcel locker/ })).toBeVisible();

  // Buyer: chooses a parcel locker in Warsaw and pays online.
  const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await buyerContext.newPage();
  await buyer.goto(`/store/${store.id}/`);
  await buyer.getByRole('button', { name: 'Add to cart' }).click();
  await expect(buyer.getByText(`E2E lamp ${suffix} added to the cart.`)).toBeVisible();
  await buyer.goto(`/store/${store.id}/checkout`);
  await buyer.getByLabel('Email').fill('parcel@example.com');
  await buyer.getByLabel('First name').fill('Anna');
  await buyer.getByLabel('Last name').fill('Nowak');
  await buyer.getByLabel('Phone').fill('+48 600 000 000');
  await buyer.getByLabel('Street and number').fill('ul. Testowa 1');
  await buyer.getByLabel('Postal code').fill('00-001');
  await buyer.getByLabel('City').fill('Warszawa');
  await buyer.getByRole('button', { name: 'Next' }).click();
  await buyer.getByLabel(/^Parcel locker/).check();
  const next = buyer.getByRole('button', { name: 'Next' });
  await expect(next).toBeDisabled(); // no point chosen yet
  await buyer.getByLabel('City, postal code or point').fill('Warszawa');
  await buyer.getByRole('button', { name: 'Find' }).click();
  await buyer.getByLabel(/^WAW02T, ul\. Puławska 99/).check();
  await buyer.getByLabel('Online payment (test simulator)').check();
  await next.click();
  await expect(buyer.getByText('Pickup point: WAW02T, ul. Puławska 99, 02-595 Warszawa')).toBeVisible();
  await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
  await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
  await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
  const orderUrl = buyer.url();
  const orderId = /\/order\/([0-9a-f-]+)/.exec(orderUrl)?.[1] ?? '';
  await buyer.getByRole('button', { name: /^Pay / }).click();
  await expect(buyer.getByText('Payment received.')).toBeVisible();

  // Merchant: starts processing, creates the shipment, prints the label, follows the tracking.
  await page.goto(`/orders/${orderId}`);
  await expect(page.getByText('Pickup point: WAW02T, ul. Puławska 99, 02-595 Warszawa')).toBeVisible();
  await page.getByRole('button', { name: 'Start processing' }).click();
  await page.getByRole('combobox', { name: 'Parcel size' }).click();
  await page.getByRole('option', { name: /^Small/ }).click();
  await page.getByRole('button', { name: 'Create shipment' }).click();
  await expect(page.getByText('Shipment created')).toBeVisible();
  await expect(page.getByText('Created', { exact: true })).toBeVisible();
  const label = await page.request.get((await page.getByRole('link', { name: 'Label (PDF)' }).getAttribute('href')) ?? '');
  expect(label.headers()['content-type']).toBe('application/pdf');

  // Each refresh of the test carrier moves the parcel one step.
  const refresh = page.getByRole('button', { name: 'Refresh tracking' });
  await refresh.click();
  await expect(page.getByText('In transit').first()).toBeVisible();
  await expect(page.getByText('Shipped').first()).toBeVisible();
  await refresh.click();
  await expect(page.getByText('Ready for pickup').first()).toBeVisible();

  // Buyer: sees the parcel and its status on the order page.
  await buyer.reload();
  await expect(buyer.getByText('Test carrier (simulator): Ready for pickup')).toBeVisible();
  await expect(buyer.getByText(/^Tracking number: \d{24}$/)).toBeVisible();
  await buyerContext.close();

  await refresh.click();
  await expect(page.getByText('Delivered').first()).toBeVisible();
  await expect(page.getByText('Completed').first()).toBeVisible();
});
