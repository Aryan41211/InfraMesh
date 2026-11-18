import { test, expect } from '@playwright/test';

test.describe('Assets', () => {
  test.beforeEach(async ({ page, request }) => {
    // Create test assets via the API before each test
    await request.post('http://127.0.0.1:8000/api/v1/assets/', {
      data: {
        asset_id: 'asset:power:bus:1',
        domain: 'power',
        asset_type: 'bus',
        label: 'Bus 1',
        status: 'active',
        provenance: 'benchmark',
        properties: {},
      },
    });
    await request.post('http://127.0.0.1:8000/api/v1/assets/', {
      data: {
        asset_id: 'asset:water:pump:1',
        domain: 'water',
        asset_type: 'pump',
        label: 'Pump 1',
        status: 'active',
        provenance: 'benchmark',
        properties: {},
      },
    });
    await page.goto('/assets');
    await page.waitForLoadState('networkidle');
    // Wait for assets table to render
    await page.waitForSelector('table', { state: 'visible', timeout: 10000 });
  });

  test('should display assets heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Infrastructure Assets' })).toBeVisible();
  });

  test('should display search and filter controls', async ({ page }) => {
    await expect(page.getByPlaceholder(/search assets/i)).toBeVisible();
    await expect(page.getByRole('combobox', { name: /domain/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /clear filters/i })).toBeVisible();
  });

  test('should display assets table', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible();
    await expect(page.getByText('Bus 1')).toBeVisible();
    await expect(page.getByText('Pump 1')).toBeVisible();
  });

  test('should have add asset button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Create new asset' })).toBeVisible();
  });

  test('should filter assets by search', async ({ page }) => {
    const searchInput = page.getByPlaceholder(/search assets/i);
    await searchInput.fill('pump');
    await page.waitForTimeout(500);
    await expect(page.getByText('Bus 1')).toBeVisible();
    await expect(page.getByText('Pump 1')).toBeVisible();
  });

  test('should open create asset modal', async ({ page }) => {
    await page.getByRole('button', { name: 'Create new asset' }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.getByPlaceholder('e.g. asset:bus_1')).toBeVisible();
    await page.keyboard.press('Escape');
  });
});
