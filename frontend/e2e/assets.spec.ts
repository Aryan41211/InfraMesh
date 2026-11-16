import { test, expect } from '@playwright/test';

test.describe('Assets', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/assets');
  });

  test('should display assets heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Infrastructure Assets' })).toBeVisible();
  });

  test('should display search and filter controls', async ({ page }) => {
    await expect(page.getByPlaceholderText(/search assets/i)).toBeVisible();
    await expect(page.getByLabelText(/domain/i)).toBeVisible();
    await expect(page.getByRole('button', { name: /clear filters/i })).toBeVisible();
  });

  test('should display assets table', async ({ page }) => {
    await expect(page.getByRole('table')).toBeVisible();
  });

  test('should have add asset button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Add Asset' })).toBeVisible();
  });

  test('should filter assets by search', async ({ page }) => {
    const searchInput = page.getByPlaceholderText(/search assets/i);
    await searchInput.fill('pump');
    await page.waitForTimeout(500);
    await expect(page.getByText('No assets have been registered yet.')).toBeVisible();
  });

  test('should open create asset modal', async ({ page }) => {
    await page.getByRole('button', { name: 'Add Asset' }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await expect(page.getByLabelText(/asset id/i)).toBeVisible();
    await page.keyboard.press('Escape');
  });
});
