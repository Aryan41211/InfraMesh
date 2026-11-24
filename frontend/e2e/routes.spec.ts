import { test, expect, type Page } from '@playwright/test';

const ROUTES = [
  { path: '/', heading: 'Infrastructure Overview' },
  { path: '/assets', heading: 'Infrastructure Assets' },
  { path: '/map', heading: 'Infrastructure Map' },
  { path: '/scenarios', heading: 'Scenario Builder' },
  { path: '/simulations', heading: 'Simulation Control' },
  { path: '/conditions', heading: 'Condition Observability' },
];

interface PageDiagnostics {
  jsErrors: string[];
  failedRequests: string[];
}

const diagnostics = new WeakMap<Page, PageDiagnostics>();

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
    diagnostics.set(page, { jsErrors, failedRequests });
  });

  for (const { path, heading } of ROUTES) {
    test(`renders ${path} with visible heading and no blank screen`, async ({
      page,
    }, testInfo) => {
      const diag = diagnostics.get(page)!;
      await page.goto(path, { waitUntil: 'domcontentloaded' });
      await expect(page.getByRole('heading', { name: heading })).toBeVisible();

      await expect(page.getByRole('link', { name: 'Overview' })).toBeVisible();

      const main = page.locator('.page').last();
      await expect(main).toBeVisible();

      const bodyWidth = await page.evaluate(() => document.body.scrollWidth);
      const viewportWidth = page.viewportSize()!.width;
      expect(bodyWidth).toBeLessThanOrEqual(viewportWidth + 2);

      await expect.poll(() => diag.jsErrors).toEqual([]);
      // The documented public demo basemap is optional; its request may be
      // blocked in offline or sandboxed environments.
      await expect
        .poll(() =>
          diag.failedRequests.filter(
            (entry) => !entry.includes('demotiles.maplibre.org')
          )
        )
        .toEqual([]);

      const name = path.replace(/^\//, '').replace(/\//g, '-') || 'root';
      await page.screenshot({
        path: testInfo.outputPath(`verify-${name}.png`),
        fullPage: true,
      });
    });
  }

  test('sidebar navigation works across routes', async ({ page }) => {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    await expect(
      page.getByRole('heading', { name: 'Infrastructure Overview' })
    ).toBeVisible();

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
