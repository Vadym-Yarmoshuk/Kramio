import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

/** Every story of the built Storybook (storybook-static/index.json), in both themes. */
interface IndexEntry {
  id: string;
  type: 'story' | 'docs';
}
const index = JSON.parse(readFileSync('storybook-static/index.json', 'utf-8')) as { entries: Record<string, IndexEntry> };
const stories = Object.values(index.entries).filter((entry) => entry.type === 'story');

test('the Storybook build has stories', () => {
  expect(stories.length).toBeGreaterThan(10);
});

for (const story of stories) {
  for (const scheme of ['light', 'dark'] as const) {
    test(`${story.id} (${scheme === 'light' ? 'White' : 'Black'})`, async ({ page }) => {
      await page.goto(`/iframe.html?id=${story.id}&viewMode=story&globals=scheme:${scheme};locale:en`);
      await expect(page.locator('html')).toHaveAttribute('data-mui-color-scheme', scheme);
      await expect(page.locator('#storybook-root > *').first()).toBeVisible();
      await page.evaluate('document.fonts.ready');
      await expect(page).toHaveScreenshot(`${story.id}-${scheme}.png`, { fullPage: true });
    });
  }
}
