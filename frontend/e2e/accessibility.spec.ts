import { AxeBuilder } from '@axe-core/playwright';
import { type BrowserContext, type Page, expect, test } from '@playwright/test';
import { apiPost, csrfToken, newOrganization, signIn, STOREFRONT_URL } from './merchant';

/**
 * Plan U3.20: key pages of the panel and the storefront have no WCAG 2.1 A or AA
 * violations that axe can find, in both themes. axe finds about a third of the problems;
 * keyboard and screen reader checks stay manual (docs/guides/accessibility.md).
 */
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

// Every exception names the rule, the element and the reason. Keep this list short.
const EXCEPTIONS: { rule: string; selector: string; reason: string }[] = [];

/** The theme menu stores the choice under MUI's default key; set it before the app loads. */
async function useScheme(context: BrowserContext, scheme: 'light' | 'dark') {
  await context.addInitScript(`window.localStorage.setItem('mui-mode', '${scheme}')`);
}

async function expectAccessible(page: Page, name: string, scheme: string) {
  await expect(page.locator('html')).toHaveAttribute('data-mui-color-scheme', scheme);
  let builder = new AxeBuilder({ page }).withTags(TAGS);
  for (const exception of EXCEPTIONS) builder = builder.exclude(exception.selector);
  const { violations } = await builder.analyze();
  const found = violations.map(
    (violation) => `${violation.id} (${violation.impact}): ${violation.nodes.map((node) => node.target.join(' ')).join(' | ')}`,
  );
  if (process.env.DEBUG_AXE) console.log(JSON.stringify(violations.map((v) => v.nodes.map((n) => [n.html, n.failureSummary]))));
  expect(found, `${name} in the ${scheme} theme`).toEqual([]);
}

for (const scheme of ['light', 'dark'] as const) {
  test(`key pages have no axe violations in the ${scheme === 'light' ? 'White' : 'Black'} theme`, async ({ page, browser }) => {
    test.setTimeout(120_000);
    await useScheme(page.context(), scheme);
    await signIn(page);
    const csrf = await csrfToken(page);
    const suffix = `${scheme}-${Date.now().toString(36)}`;
    await newOrganization(page.request, csrf, suffix);
    const store = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/stores/', { name: `E2E a11y ${suffix}`, status: 'active' });
    const product = await apiPost<{ id: string; slug: string }>(page.request, csrf, '/api/v1/products/', {
      store_id: store.id,
      name: `Mug ${suffix}`,
      status: 'active',
    });
    const variant = await apiPost<{ id: string }>(page.request, csrf, `/api/v1/products/${product.id}/variants/`, { sku: `MUG-${suffix}`.toUpperCase() });
    await apiPost(page.request, csrf, `/api/v1/products/variants/${variant.id}/prices/`, { amount: '49.00', currency: 'PLN' });
    const warehouse = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/warehouses/', { name: `E2E ${suffix}` });
    await apiPost(page.request, csrf, '/api/v1/inventory/adjustments/', { warehouse_id: warehouse.id, variant_id: variant.id, delta: 10, reason: 'Delivery' });
    const order = await apiPost<{ id: string }>(page.request, csrf, '/api/v1/orders/', {
      store_id: store.id,
      customer: { email: `a11y-${suffix}@example.com`, first_name: 'Ewa', last_name: 'Nowak' },
      items: [{ variant_id: variant.id, quantity: 1 }],
    });

    const panelPages: [string, string, string][] = [
      ['Overview', '/', 'Overview'],
      ['Orders', '/orders', 'Orders'],
      ['Order', `/orders/${order.id}`, 'Order'],
      ['Products', '/products', 'Products'],
      ['Product', `/products/${product.id}`, `Mug ${suffix}`],
      ['Store settings', `/stores/${store.id}`, `E2E a11y ${suffix}`],
      ['Reports', '/reports', 'Sales reports'],
      ['Organization', '/organization', `E2E ${suffix}`],
    ];
    for (const [name, path, heading] of panelPages) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1, name: new RegExp(heading) })).toBeVisible();
      await page.waitForLoadState('networkidle');
      await expectAccessible(page, name, scheme);
    }

    const buyerContext = await browser.newContext({ baseURL: STOREFRONT_URL });
    await useScheme(buyerContext, scheme);
    const buyer = await buyerContext.newPage();
    await buyer.goto(`/store/${store.id}/`);
    await expect(buyer.getByText(`Mug ${suffix}`).first()).toBeVisible();
    await expectAccessible(buyer, 'Storefront home', scheme);
    await buyer.goto(`/store/${store.id}/product/${product.slug}`);
    await expect(buyer.getByRole('heading', { level: 1, name: `Mug ${suffix}` })).toBeVisible();
    await expectAccessible(buyer, 'Product page', scheme);
    await buyer.getByRole('button', { name: 'Add to cart' }).click();
    await expect(buyer.getByText(`Mug ${suffix} added to the cart.`)).toBeVisible();
    await buyer.getByRole('button', { name: /^Cart/ }).click();
    await expect(buyer.getByRole('dialog')).toBeVisible();
    await expectAccessible(buyer, 'Cart', scheme);
    await buyer.goto(`/store/${store.id}/checkout`);
    await expect(buyer.getByLabel('Email')).toBeVisible();
    await expectAccessible(buyer, 'Checkout', scheme);
    await buyerContext.close();
  });
}
