import { test, expect } from '@playwright/test';

test.describe('Conditions', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/conditions');
  });

  test('should display condition observability heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Condition Observability' })).toBeVisible();
  });

  test('should display run picker when no run selected', async ({ page }) => {
    await expect(page.getByText(/select a simulation run/i)).toBeVisible();
  });

  test('should show no runs message when none exist', async ({ page }) => {
    await expect(page.getByText('No simulation runs found. Run a simulation first.')).toBeVisible();
  });
});
