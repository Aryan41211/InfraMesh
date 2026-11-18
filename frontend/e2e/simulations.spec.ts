import { test, expect } from '@playwright/test';

test.describe('Simulations', () => {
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
    await request.post('http://127.0.0.1:8000/api/v1/scenarios/', {
      data: {
        scenario_id: 'scenario:test:1',
        title: 'Test Scenario',
        description: 'A test scenario',
        horizon_seconds: 3600,
        macro_step_seconds: 300,
      },
    });
    await page.goto('/simulations');
    await page.waitForLoadState('networkidle');
    // Wait for page content to render
    await page.waitForSelector('text=Simulation Control', { state: 'visible', timeout: 10000 });
  });

  test('should display simulations heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Simulation Control' })).toBeVisible();
  });

  test('should display run simulation button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should show simulation runs list when runs exist', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should run a simulation', async ({ page }) => {
    await page.getByRole('button', { name: 'Run Simulation' }).click();
    await expect(page.getByRole('button', { name: /running/i })).toBeVisible();
  });
});
