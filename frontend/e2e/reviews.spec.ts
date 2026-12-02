import { expect, test } from '@playwright/test';
import { createBuyer, deleteBuyer } from './keycloak';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

test('a buyer reviews a received product, the merchant publishes and answers it', async ({ page, browser }) => {
  test.setTimeout(90_000);
  await signIn(page);
  const csrf = await csrfToken(page);
  const suffix = Date.now().toString(36);
  await newOrganization(page.request, csrf, suffix);
  const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E reviews ${suffix}`, status: 'active' });
  const product = await apiPost<{ id: string; slug: string }>(page.request, csrf, '/api/v1/products/', {
    store_id: store.id,
    name: `Course ${suffix}`,
    product_type: 'digital',
    status: 'active',
  });
  const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `COURSE-${suffix}`.toUpperCase() });
  await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '49.00', currency: 'PLN' });
  const buyerUser = await createBuyer();
  const context = await browser.newContext({ baseURL: STOREFRONT_URL });
  const buyer = await context.newPage();
  const productPage = `/store/${store.id}/product/${product.slug}`;

  try {
    // The buyer signs in and buys the product.
    await buyer.goto(`/store/${store.id}/account`);
    await buyer.getByRole('link', { name: 'Sign in' }).first().click();
    await buyer.locator('#username').fill(buyerUser.email);
    await buyer.locator('#password').fill(buyerUser.password);
    await buyer.locator('#kc-login').click();
    await expect(buyer).toHaveURL(new RegExp(`/store/${store.id}/account$`));
    await buyer.goto(productPage);
    await expect(buyer.getByText('You can review products after you receive them.')).toBeVisible();
    await buyer.getByRole('button', { name: 'Add to cart' }).click();
    await buyer.goto(`/store/${store.id}/checkout`);
    await expect(buyer.getByLabel('Email')).toHaveValue(buyerUser.email);
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('button', { name: 'Next' }).click();
    await buyer.getByRole('checkbox', { name: /I accept the store terms/ }).check();
    await buyer.getByRole('checkbox', { name: /immediate delivery of the digital products/ }).check();
    await buyer.getByRole('button', { name: /Order with obligation to pay/ }).click();
    await expect(buyer).toHaveURL(/\/order\/[0-9a-f-]+#token=/);
    const orderId = /\/order\/([0-9a-f-]+)/.exec(buyer.url())?.[1] ?? '';

    // The merchant confirms the payment and ships the order.
    await apiPost(page.request, csrf, `/api/v1/orders/${orderId}/mark-paid/`, {});
    for (const status of ['processing', 'shipped']) {
      const response = await page.request.patch(`/api/v1/orders/${orderId}/`, { data: { status }, headers: { 'X-CSRFToken': csrf } });
      expect(response.ok(), await response.text()).toBe(true);
    }

    // The buyer writes a review; it waits for approval.
    await buyer.goto(productPage);
    const form = buyer.getByRole('form', { name: 'Write a review' });
    // The stars are radio buttons; choose one with the keyboard.
    await form.getByRole('radio', { name: '4 Stars' }).focus();
    await buyer.keyboard.press('Space');
    await expect(form.getByRole('radio', { name: '4 Stars' })).toBeChecked();
    await form.getByRole('textbox', { name: 'Title' }).fill('Clear and practical');
    await form.getByRole('textbox', { name: 'Your review' }).fill('Short lessons, good examples.');
    await form.getByRole('button', { name: 'Send review' }).click();
    await expect(buyer.getByText("Thank you! Your review waits for the store's approval.")).toBeVisible();
    await expect(buyer.getByText('No reviews yet.')).toBeVisible();

    // The merchant publishes and answers it.
    await page.goto('/reviews');
    const row = page.getByRole('row', { name: /Clear and practical/ });
    await row.getByRole('button', { name: 'Publish' }).click();
    await expect(page.getByText('The review is published.')).toBeVisible();
    await page.getByRole('tab', { name: 'Published' }).click();
    await page.getByRole('row', { name: /Clear and practical/ }).getByRole('button', { name: 'Answer' }).click();
    await page.getByRole('textbox', { name: 'Public answer' }).fill('Thank you, Ewa!');
    await page.getByRole('button', { name: 'Save' }).click();

    // Everyone sees it with the rating and the answer.
    await buyer.reload();
    const reviews = buyer.getByRole('region', { name: /Reviews \(1\)/ });
    await expect(reviews.getByRole('img', { name: 'Rated 4.0 out of 5 from 1 reviews' })).toBeVisible();
    await expect(reviews).toContainText('Clear and practical');
    await expect(reviews).toContainText('Verified purchase');
    await expect(reviews).toContainText('Thank you, Ewa!');
    await expect(buyer.getByText('Your review is published.')).toBeVisible();
  } finally {
    await context.close();
    await deleteBuyer(buyerUser.id);
  }
});
