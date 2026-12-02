import { defineConfig, devices } from '@playwright/test';

/**
 * Visual tests (plan U3.21): screenshots of every Storybook story in the White and Black
 * themes, compared with the images in visual/__screenshots__.
 *
 * Fonts and anti-aliasing differ between systems, so the tests run only in the official
 * Playwright image (Linux), locally and in CI: `just visual`, and `just visual-update` to
 * accept intended changes. The image tag must match the @playwright/test version.
 */
export default defineConfig({
  testDir: './visual',
  snapshotPathTemplate: '{testDir}/__screenshots__/{arg}{ext}',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never', outputFolder: 'visual-report' }]] : 'list',
  outputDir: 'visual-results',
  expect: { toHaveScreenshot: { animations: 'disabled', caret: 'hide', maxDiffPixelRatio: 0.001 } },
  use: {
    baseURL: 'http://127.0.0.1:6007',
    ...devices['Desktop Chrome'],
    viewport: { width: 1024, height: 768 },
    deviceScaleFactor: 1,
    locale: 'en-GB',
    timezoneId: 'Europe/Warsaw',
  },
  webServer: {
    command: 'node scripts/serve-static.mjs storybook-static 6007',
    url: 'http://127.0.0.1:6007/index.json',
    reuseExistingServer: false,
  },
});
