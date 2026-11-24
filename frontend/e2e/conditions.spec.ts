import { test, expect } from '@playwright/test';
import {
  createAssetFixture,
  createScenarioFixture,
  createSimulationFixture,
} from './support/fixtures';

test.describe('Conditions', () => {
  let runId: string;

  test.beforeEach(async ({ page, request }) => {
    await createAssetFixture(request, {
      domain: 'power',
      asset_type: 'bus',
      label: 'Bus 1',
    });
    await createScenarioFixture(request);
    runId = await createSimulationFixture(request);
    await page.goto('/conditions');
    await expect(
      page.getByRole('heading', { name: 'Condition Observability' })
    ).toBeVisible();
  });

  test('should display condition observability heading', async ({ page }) => {
    await expect(
      page.getByRole('heading', { name: 'Condition Observability' })
    ).toBeVisible();
  });

  test('should display run picker when no run selected', async ({ page }) => {
    await expect(page.getByText(/select a simulation run/i)).toBeVisible();
  });

  test('should display the created run in the picker', async ({ page }) => {
    await expect(page.getByText(runId)).toBeVisible();
    await expect(page.locator('li[role="button"]').first()).toBeVisible();
  });
});
