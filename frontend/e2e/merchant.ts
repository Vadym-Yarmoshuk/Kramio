/** Merchant helpers shared by the end-to-end tests. */
import { type APIRequestContext, type Page, expect } from '@playwright/test';
import { readTestUser, type TestUser } from './keycloak';

/** The public storefront app has its own host; buyers' browser contexts use it as baseURL. */
export const STOREFRONT_URL = process.env.E2E_STOREFRONT_URL ?? 'http://shop.localhost:8080';

export async function signIn(page: Page, user: TestUser = readTestUser()) {
  await page.goto('/');
  await page.getByRole('link', { name: 'Continue with single sign-on' }).click();
  await page.locator('#username').fill(user.email);
  await page.locator('#password').fill(user.password);
  await page.locator('#kc-login').click();
  const onboarding = page.getByRole('heading', { name: 'Create your organization' });
  const panel = page.getByRole('link', { name: 'Products' });
  // A new user sees the onboarding form inside the panel layout, so both can be visible.
  await expect(onboarding.or(panel).first()).toBeVisible();
  if (await onboarding.isVisible()) {
    await page.getByLabel('Organization name').fill(`E2E ${Date.now()}`);
    await page.getByRole('button', { name: 'Create organization' }).click();
    await expect(panel).toBeVisible();
  }
}

/** JSON API call in the signed-in merchant's session (cookies of the page). */
export async function apiPost<T>(request: APIRequestContext, csrf: string, path: string, data: object): Promise<T> {
  const response = await request.post(path, { data, headers: { 'X-CSRFToken': csrf } });
  expect(response.ok(), `${path}: ${response.status()} ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

/** CSRF token of the signed-in merchant's session, for unsafe API calls. */
export async function csrfToken(page: Page): Promise<string> {
  const response = await page.request.get('/api/v1/identity/auth/csrf/');
  return ((await response.json()) as { csrfToken: string }).csrfToken;
}

/**
 * A fresh organization for one test, selected in the merchant's session. Tests do not
 * share stores or products, and plan limits (Pro) apply per organization.
 */
export async function newOrganization(request: APIRequestContext, csrf: string, suffix: string): Promise<string> {
  const organization = await apiPost<{ id: string }>(request, csrf, '/api/v1/organizations/', {
    name: `E2E ${suffix}`,
    slug: `e2e-${suffix}`,
  });
  return organization.id;
}
