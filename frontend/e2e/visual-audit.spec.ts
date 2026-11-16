import { test, expect } from '@playwright/test';

test.describe('Visual Audit', () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
  });

  test('Dashboard screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/dashboard-desktop.png', fullPage: true });
  });

  test('Assets screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/assets');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/assets-desktop.png', fullPage: true });
  });

  test('Map screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/map');
    await page.waitForTimeout(5000);
    await page.screenshot({ path: 'test-results/map-desktop.png', fullPage: true });
  });

  test('Scenarios screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/scenarios');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/scenarios-desktop.png', fullPage: true });
  });

  test('Simulations screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/simulations');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/simulations-desktop.png', fullPage: true });
  });

  test('Conditions screenshot', async ({ page }) => {
    await page.goto('http://127.0.0.1:5173/conditions');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/conditions-desktop.png', fullPage: true });
  });

  test('Mobile dashboard screenshot', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto('http://127.0.0.1:5173/');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: 'test-results/dashboard-mobile.png', fullPage: true });
  });
});
