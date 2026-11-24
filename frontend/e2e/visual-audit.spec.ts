import { test, expect, type Page } from '@playwright/test';

const VIEWS = [
  { name: 'dashboard', path: '/', heading: 'Infrastructure Overview' },
  { name: 'assets', path: '/assets', heading: 'Infrastructure Assets' },
  { name: 'map', path: '/map', heading: 'Infrastructure Map' },
  { name: 'scenarios', path: '/scenarios', heading: 'Scenario Builder' },
  { name: 'simulations', path: '/simulations', heading: 'Simulation Control' },
  { name: 'conditions', path: '/conditions', heading: 'Condition Observability' },
];

async function openView(page: Page, path: string, heading: string) {
  await page.goto(path, { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('heading', { name: heading })).toBeVisible();
}

test.describe('Visual Audit', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
  });

  for (const view of VIEWS) {
    test(`${view.name} screenshot`, async ({ page }, testInfo) => {
      await openView(page, view.path, view.heading);
      if (view.name === 'map') {
        await expect(page.locator('#maplibre-map')).toHaveCount(1);
      }
      await page.screenshot({
        path: testInfo.outputPath(`${view.name}-desktop.png`),
        fullPage: true,
      });
    });
  }

  test('Mobile dashboard screenshot', async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await openView(page, '/', 'Infrastructure Overview');
    await page.screenshot({
      path: testInfo.outputPath('dashboard-mobile.png'),
      fullPage: true,
    });
  });
});
