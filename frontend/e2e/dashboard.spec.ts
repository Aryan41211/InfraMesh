import { test, expect } from '@playwright/test';

test.describe('Dashboard', () => {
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
    await request.post('http://127.0.0.1:8000/api/v1/scenarios/', {
      data: {
        scenario_id: 'scenario:test:1',
        title: 'Test Scenario',
        description: 'A test scenario',
        horizon_seconds: 3600,
        macro_step_seconds: 300,
      },
    });
    await request.post('http://127.0.0.1:8000/api/v1/simulations/', {
      data: {
        horizon_seconds: 3600,
        macro_step_seconds: 300,
        seed: 42,
      },
    });
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    // Wait for dashboard content to render
    await page.waitForSelector('text=Infrastructure Overview', { state: 'visible', timeout: 10000 });
  });

  test('should display dashboard heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Infrastructure Overview' })).toBeVisible();
  });

  test('should display summary metric cards', async ({ page }) => {
    await expect(page.getByText('Total Assets')).toBeVisible();
    await expect(page.locator('.metric-label').filter({ hasText: 'Scenarios' })).toBeVisible();
    await expect(page.getByText('Simulation Runs')).toBeVisible();
  });

  test('should display domain metric cards', async ({ page }) => {
    await expect(page.getByText('Power Assets')).toBeVisible();
    await expect(page.getByText('Water Assets')).toBeVisible();
    await expect(page.getByText('Transport Assets')).toBeVisible();
  });

  test('should display recent assets table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Assets' })).toBeVisible();
  });

  test('should display recent simulations table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Simulations' })).toBeVisible();
  });

  test('should have quick action buttons', async ({ page }) => {
    await expect(page.getByRole('link', { name: 'Explore Assets' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'View Map' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Configure Scenario' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should navigate to assets page', async ({ page }) => {
    await page.getByRole('link', { name: 'Explore Assets' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Assets' })).toBeVisible();
  });

  test('should navigate to scenarios page', async ({ page }) => {
    await page.getByRole('link', { name: 'Configure Scenario' }).click();
    await expect(page.getByRole('heading', { name: 'Scenario Builder' })).toBeVisible();
  });

  test('should navigate to simulations page', async ({ page }) => {
    await page.getByRole('link', { name: 'Run Simulation' }).click();
    await expect(page.getByRole('heading', { name: 'Simulation Control' })).toBeVisible();
  });
});
