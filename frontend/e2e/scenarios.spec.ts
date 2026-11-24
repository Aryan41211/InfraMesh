import { test, expect } from '@playwright/test';
import { createAssetFixture, uniqueFixtureId } from './support/fixtures';

test.describe('Scenarios', () => {
  let scenarioId: string;

  test.beforeEach(async ({ page, request }) => {
    await createAssetFixture(request, {
      domain: 'power',
      asset_type: 'bus',
      label: 'Bus 1',
    });
    scenarioId = uniqueFixtureId('scenario:e2e:ui');
    await page.goto('/scenarios');
    await expect(
      page.getByRole('heading', { name: 'Scenario Builder' })
    ).toBeVisible();
  });

  test('should display scenario builder heading', async ({ page }) => {
    await expect(
      page.getByRole('heading', { name: 'Scenario Builder' })
    ).toBeVisible();
  });

  test('should display scenario creation form', async ({ page }) => {
    await expect(page.locator('input[name="scenario_id"]')).toBeVisible();
    await expect(page.locator('input[name="title"]')).toBeVisible();
    await expect(page.locator('textarea[name="description"]')).toBeVisible();
    await expect(page.locator('input[name="horizon_seconds"]')).toBeVisible();
    await expect(page.locator('input[name="macro_step_seconds"]')).toBeVisible();
  });

  test('should create a scenario', async ({ page }) => {
    await page.locator('input[name="scenario_id"]').fill(scenarioId);
    await page.locator('input[name="title"]').fill('E2E Test Scenario');
    await page.locator('textarea[name="description"]').fill('An E2E test scenario');
    await page.locator('input[name="horizon_seconds"]').fill('3600');
    await page.locator('input[name="macro_step_seconds"]').fill('300');

    await page.getByRole('button', { name: 'Create Scenario' }).click();

    await expect(page.getByText(`${scenarioId} • 0 events`)).toBeVisible();
  });

  test('should show validation errors for empty required fields', async ({ page }) => {
    await page.getByRole('button', { name: 'Create Scenario' }).click();
    await expect(page.getByText(/scenario id is required/i)).toBeVisible();
    await expect(page.getByText(/title is required/i)).toBeVisible();
  });

  test('should navigate to map page', async ({ page }) => {
    await page.locator('a').filter({ hasText: 'View Map' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Map' })).toBeVisible();
  });
});
