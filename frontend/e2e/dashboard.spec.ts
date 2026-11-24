import { test, expect } from '@playwright/test';
import {
  createAssetFixture,
  createScenarioFixture,
  createSimulationFixture,
  uniqueFixtureToken,
} from './support/fixtures';

test.describe('Dashboard', () => {
  let runId: string;
  let busLabel: string;
  let pumpLabel: string;

  test.beforeEach(async ({ page, request }) => {
    busLabel = `Bus ${uniqueFixtureToken()}`;
    pumpLabel = `Pump ${uniqueFixtureToken()}`;
    await createAssetFixture(request, {
      domain: 'power',
      asset_type: 'bus',
      label: busLabel,
    });
    await createAssetFixture(request, {
      domain: 'water',
      asset_type: 'pump',
      label: pumpLabel,
    });
    await createScenarioFixture(request);
    runId = await createSimulationFixture(request);
    await page.goto('/');
    await expect(
      page.getByRole('heading', { name: 'Infrastructure Overview' })
    ).toBeVisible();
  });

  test('should display dashboard heading', async ({ page }) => {
    await expect(
      page.getByRole('heading', { name: 'Infrastructure Overview' })
    ).toBeVisible();
  });

  test('should display summary metric cards', async ({ page }) => {
    await expect(page.getByText('Total Assets')).toBeVisible();
    await expect(page.locator('.metric-label').filter({ hasText: 'Scenarios' })).toBeVisible();
    await expect(page.locator('.metric-label').filter({ hasText: 'Simulation Runs' })).toBeVisible();
  });

  test('should display domain metric cards', async ({ page }) => {
    await expect(page.getByText('Power Assets')).toBeVisible();
    await expect(page.getByText('Water Assets')).toBeVisible();
    await expect(page.getByText('Transport Assets')).toBeVisible();
  });

  test('should display recent assets table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Assets' })).toBeVisible();
    const card = page
      .locator('.card')
      .filter({ has: page.getByRole('heading', { name: 'Recent Assets' }) });
    const table = card.getByRole('table');
    await expect(table).toBeVisible();
    await expect(table.locator('tbody tr').first()).toBeVisible();
  });

  test('should display recent simulations table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Simulations' })).toBeVisible();
    await expect(page.getByText(runId)).toBeVisible();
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
