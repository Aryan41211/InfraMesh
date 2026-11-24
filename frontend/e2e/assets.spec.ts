import { test, expect } from '@playwright/test';
import { createAssetFixture } from './support/fixtures';

test.describe('Assets', () => {
  test.beforeEach(async ({ page, request }) => {
    await createAssetFixture(request, {
      domain: 'power',
      asset_type: 'bus',
      label: 'Bus 1',
    });
    await createAssetFixture(request, {
      domain: 'water',
      asset_type: 'pump',
      label: 'Pump 1',
    });
    await page.goto('/assets');
    await expect(
      page.getByRole('heading', { name: 'Infrastructure Assets' })
    ).toBeVisible();
  });

  test('should display assets heading', async ({ page }) => {
    await expect(
      page.getByRole('heading', { name: 'Infrastructure Assets' })
    ).toBeVisible();
  });

  test('should display search and filter controls', async ({ page }) => {
    await expect(page.getByPlaceholder(/search assets/i)).toBeVisible();
    await expect(page.getByRole('combobox', { name: /domain/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /clear filters/i })).toBeVisible();
  });

  test('should display assets table', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible();
    await expect(page.getByText('Bus 1')).toBeVisible();
    await expect(page.getByText('Pump 1')).toBeVisible();
  });

  test('should have add asset button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Create new asset' })).toBeVisible();
  });

  test('should filter assets by search', async ({ page }) => {
    const searchInput = page.getByPlaceholder(/search assets/i);
    await searchInput.fill('pump');
    await expect(page.getByText('Bus 1')).toBeHidden();
    await expect(page.getByText('Pump 1')).toBeVisible();
  });

  test('should open create asset modal', async ({ page }) => {
    await page.getByRole('button', { name: 'Create new asset' }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.getByPlaceholder('e.g. asset:bus_1')).toBeVisible();
    await page.keyboard.press('Escape');
  });
});
