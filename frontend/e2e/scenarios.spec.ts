import { test, expect } from '@playwright/test';

test.describe('Scenarios', () => {
  test.beforeEach(async ({ page, request }) => {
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
    await page.goto('/scenarios');
    await page.waitForLoadState('networkidle');
    // Wait for scenario form to render
    await page.waitForSelector('text=Scenario Builder', { state: 'visible', timeout: 10000 });
  });

  test('should display scenario builder heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Scenario Builder' })).toBeVisible();
  });

  test('should display scenario creation form', async ({ page }) => {
    await expect(page.locator('input[name="scenario_id"]')).toBeVisible();
    await expect(page.locator('input[name="title"]')).toBeVisible();
    await expect(page.locator('textarea[name="description"]')).toBeVisible();
    await expect(page.locator('input[name="horizon_seconds"]')).toBeVisible();
    await expect(page.locator('input[name="macro_step_seconds"]')).toBeVisible();
  });

  test('should create a scenario', async ({ page }) => {
    await page.locator('input[name="scenario_id"]').fill('scenario:e2e_test');
    await page.locator('input[name="title"]').fill('E2E Test Scenario');
    await page.locator('textarea[name="description"]').fill('An E2E test scenario');
    await page.locator('input[name="horizon_seconds"]').fill('3600');
    await page.locator('input[name="macro_step_seconds"]').fill('300');

    await page.getByRole('button', { name: 'Create Scenario' }).click();

    await expect(page.getByText('scenario:e2e_test')).toBeVisible();
  });

  test('should show validation errors for empty required fields', async ({ page }) => {
    await page.getByRole('button', { name: 'Create Scenario' }).click();
    await expect(page.getByText(/scenario id is required/i)).toBeVisible();
    await expect(page.getByText(/title is required/i)).toBeVisible();
  });

  test('should navigate to map page', async ({ page }) => {
    await page.getByRole('link', { name: 'View Map' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Map' })).toBeVisible();
  });
});
