import { test, expect } from '@playwright/test';

const ROUTES = [
  { path: '/', heading: 'Infrastructure Overview' },
  { path: '/assets', heading: 'Infrastructure Assets' },
  { path: '/map', heading: 'Infrastructure Map' },
  { path: '/scenarios', heading: 'Scenario Builder' },
  { path: '/simulations', heading: 'Simulation Control' },
  { path: '/conditions', heading: 'Condition Observability' },
];

test.describe('All routes render actual content (backend available, empty data)', () => {
  test.beforeEach(async ({ page }) => {
    const jsErrors: string[] = [];
    const failedRequests: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') jsErrors.push(msg.text());
    });
    page.on('pageerror', (err) => jsErrors.push(err.message));
    page.on('requestfailed', (req) =>
      failedRequests.push(`${req.url()} ${req.failure()?.errorText}`)
    );
    (page as any)._diag = { jsErrors, failedRequests };
  });

  for (const { path, heading } of ROUTES) {
    test(`renders ${path} with visible heading and no blank screen`, async ({
      page,
    }) => {
      const diag = (page as any)._diag;
      await page.goto(path, { waitUntil: 'networkidle' });
      await page.waitForTimeout(2000);

      // Main content heading visible
      await expect(page.getByRole('heading', { name: heading })).toBeVisible();

      // Sidebar present and navigable
      await expect(page.getByRole('link', { name: 'Overview' })).toBeVisible();

      // Content is not hidden behind the sidebar: main content area visible
      const main = page.locator('.page').last();
      await expect(main).toBeVisible();

      // No horizontal clipping: body not overflowing
      const bodyWidth = await page.evaluate(() => document.body.scrollWidth);
      const viewportWidth = page.viewportSize()!.width;
      expect(bodyWidth).toBeLessThanOrEqual(viewportWidth + 2);

      // No uncaught JS exceptions or failed network requests
      expect(diag.jsErrors).toEqual([]);
      expect(diag.failedRequests).toEqual([]);

      await page.screenshot({
        path: `test-results/verify-${path.replace(/\//g, '') || 'root'}.png`,
        fullPage: true,
      });
    });
  }

  test('sidebar navigation works across routes', async ({ page }) => {
    await page.goto('/', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);

    const sidebar = page.locator('nav[aria-label="Main navigation"]');

    await sidebar.getByRole('link', { name: 'Assets' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Assets' })).toBeVisible();

    await sidebar.getByRole('link', { name: 'Map' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Map' })).toBeVisible();

    await sidebar.getByRole('link', { name: 'Scenarios' }).click();
    await expect(page.getByRole('heading', { name: 'Scenario Builder' })).toBeVisible();

    await sidebar.getByRole('link', { name: 'Simulations' }).click();
    await expect(page.getByRole('heading', { name: 'Simulation Control' })).toBeVisible();

    await sidebar.getByRole('link', { name: 'Conditions' }).click();
    await expect(page.getByRole('heading', { name: 'Condition Observability' })).toBeVisible();

    await sidebar.getByRole('link', { name: 'Overview' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Overview' })).toBeVisible();
  });
});
