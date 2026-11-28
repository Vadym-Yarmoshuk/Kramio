import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end tests run against the full Docker Compose stack (`docker compose up`).
 * They use the browser on the host, because Keycloak redirects to localhost:8081.
 *
 * Environment variables (defaults match .env.example, local development only):
 * - E2E_BASE_URL            merchant panel URL              (http://localhost:8080)
 * - E2E_STOREFRONT_URL      storefront URL                  (http://shop.localhost:8080; only
 *                           the browser opens it, so no hosts-file entry is needed)
 * - E2E_KEYCLOAK_URL        Keycloak URL                    (http://localhost:8081)
 * - KEYCLOAK_ADMIN, KEYCLOAK_ADMIN_PASSWORD  Keycloak admin used to create the test user
 */
export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  globalTeardown: './e2e/global-teardown.ts',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8080',
    locale: 'en-GB',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },
  projects: [
    // Runs first: it needs the test user's very first sign-in (no organization yet).
    { name: 'onboarding', testMatch: /onboarding\.spec\.ts/, use: { ...devices['Desktop Chrome'] } },
    {
      name: 'chromium',
      testIgnore: /onboarding\.spec\.ts/,
      dependencies: ['onboarding'],
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
