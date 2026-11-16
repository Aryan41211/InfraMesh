import { test, expect } from '@playwright/test';

test.describe('Simulations', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/simulations');
  });

  test('should display simulations heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Simulation Control' })).toBeVisible();
  });

  test('should display run simulation button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should show empty state when no runs', async ({ page }) => {
    await expect(page.getByText('No simulation runs yet')).toBeVisible();
  });

  test('should run a simulation', async ({ page }) => {
    await page.getByRole('button', { name: 'Run Simulation' }).click();
    await expect(page.getByRole('button', { name: /running/i })).toBeVisible();
  });
});
