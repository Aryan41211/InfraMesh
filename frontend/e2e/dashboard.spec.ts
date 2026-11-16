import { test, expect } from '@playwright/test';

test.describe('Dashboard', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('should display dashboard heading', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Infrastructure Overview' })).toBeVisible();
  });

  test('should display summary metric cards', async ({ page }) => {
    await expect(page.getByText('Total Assets')).toBeVisible();
    await expect(page.getByText('Scenarios')).toBeVisible();
    await expect(page.getByText('Simulation Runs')).toBeVisible();
  });

  test('should display domain metric cards', async ({ page }) => {
    await expect(page.getByText('Power Assets')).toBeVisible();
    await expect(page.getByText('Water Assets')).toBeVisible();
    await expect(page.getByText('Transport Assets')).toBeVisible();
  });

  test('should display recent assets table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Assets' })).toBeVisible();
  });

  test('should display recent simulations table', async ({ page }) => {
    await expect(page.getByRole('heading', { name: 'Recent Simulations' })).toBeVisible();
  });

  test('should have quick action buttons', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Explore Assets' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'View Map' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Configure Scenario' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Run Simulation' })).toBeVisible();
  });

  test('should navigate to assets page', async ({ page }) => {
    await page.getByRole('button', { name: 'Explore Assets' }).click();
    await expect(page.getByRole('heading', { name: 'Infrastructure Assets' })).toBeVisible();
  });

  test('should navigate to scenarios page', async ({ page }) => {
    await page.getByRole('button', { name: 'Configure Scenario' }).click();
    await expect(page.getByRole('heading', { name: 'Scenario Builder' })).toBeVisible();
  });

  test('should navigate to simulations page', async ({ page }) => {
    await page.getByRole('button', { name: 'Run Simulation' }).click();
    await expect(page.getByRole('heading', { name: 'Simulation Control' })).toBeVisible();
  });
});
