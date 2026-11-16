import { test, expect } from '@playwright/test';

test.describe('Scenarios', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/scenarios');
  });

  test('should display scenario builder heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Scenario Builder' })).toBeVisible();
  });

  test('should display scenario creation form', async ({ page }) => {
    await expect(page.getByLabelText(/scenario id/i)).toBeVisible();
    await expect(page.getByLabelText(/title/i)).toBeVisible();
    await expect(page.getByLabelText(/description/i)).toBeVisible();
    await expect(page.getByLabelText(/horizon \(seconds\)/i)).toBeVisible();
    await expect(page.getByLabelText(/macro step \(seconds\)/i)).toBeVisible();
  });

  test('should create a scenario', async ({ page }) => {
    await page.getByLabelText(/scenario id/i).fill('scenario:e2e_test');
    await page.getByLabelText(/title/i).fill('E2E Test Scenario');
    await page.getByLabelText(/description/i).fill('An E2E test scenario');
    await page.getByLabelText(/horizon \(seconds\)/i).fill('3600');
    await page.getByLabelText(/macro step \(seconds\)/i).fill('300');

    await page.getByRole('button', { name: 'Create Scenario' }).click();

    await expect(page.getByText('scenario:e2e_test')).toBeVisible();
  });

  test('should show validation errors for empty required fields', async ({ page }) => {
    await page.getByRole('button', { name: 'Create Scenario' }).click();
    await expect(page.getByText(/scenario id is required/i)).toBeVisible();
    await expect(page.getByText(/title is required/i)).toBeVisible();
  });

  test('should navigate to map page', async ({ page }) => {
    await page.getByRole('button', { name: 'View Map' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Map' })).toBeVisible();
  });
});
