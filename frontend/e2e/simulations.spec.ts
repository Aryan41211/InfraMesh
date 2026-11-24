import { test, expect } from '@playwright/test';
import {
  createAssetFixture,
  createScenarioFixture,
} from './support/fixtures';

test.describe('Simulations', () => {
  test.beforeEach(async ({ page, request }) => {
    await createAssetFixture(request, {
      domain: 'power',
      asset_type: 'bus',
      label: 'Bus 1',
    });
    await createScenarioFixture(request);
    await page.goto('/simulations');
    await expect(
      page.getByRole('heading', { name: 'Simulation Control' })
    ).toBeVisible();
  });

  test('should display simulations heading', async ({ page }) => {
    await expect(
      page.getByRole('heading', { name: 'Simulation Control' })
    ).toBeVisible();
  });

  test('should display run simulation button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should show simulation runs list', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible();
  });

  test('should run a simulation', async ({ page }) => {
    await page.getByRole('button', { name: 'Run Simulation' }).click();
    await expect(page.getByRole('button', { name: /running/i })).toBeVisible();
  });
});
