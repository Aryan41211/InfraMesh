import { test, expect } from '@playwright/test';

test.describe('Conditions', () => {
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
    await page.goto('/conditions');
    await page.waitForLoadState('networkidle');
    // Wait for page content to render
    await page.waitForSelector('text=Condition Observability', { state: 'visible', timeout: 10000 });
  });

  test('should display condition observability heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Condition Observability' })).toBeVisible();
  });

  test('should display run picker when no run selected', async ({ page }) => {
    await expect(page.getByText(/select a simulation run/i)).toBeVisible();
  });

  test('should display run picker with existing runs', async ({ page }) => {
    await expect(page.getByText(/select a simulation run/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /run:/ })).toBeVisible();
  });
});
