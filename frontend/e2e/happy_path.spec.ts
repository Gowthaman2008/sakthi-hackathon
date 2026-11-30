import { expect, test } from '@playwright/test';

test.describe('ZeroDefect AI happy path', () => {
  test('desktop 1440px full workflow', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    // Persistent synthetic banner
    await expect(page.getByText('SYNTHETIC DEMO DATA:')).toBeVisible();
    await expect(page.getByText('Quality Intelligence Overview')).toBeVisible();
    await expect(page.getByText('9,500', { exact: true })).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText('1,877', { exact: true })).toBeVisible();

    // Root Cause page
    await page.getByRole('link', { name: 'Root Cause', exact: true }).click();
    await expect(page.getByText('Root Cause & Recurrence Explorer')).toBeVisible();

    // Risk Predictor: Baseline then Elevated
    await page.getByRole('link', { name: 'Risk Predictor' }).click();
    await expect(page.getByText('Pre-Dispatch Risk Predictor')).toBeVisible();
    await page.getByRole('button', { name: 'Load Baseline' }).click();
    await page.getByRole('button', { name: 'Predict 30d Risk' }).click();
    await expect(page.getByText('BELOW THRESHOLD')).toBeVisible({ timeout: 10_000 });

    await page.getByRole('button', { name: 'Load Elevated Risk' }).click();
    await page.getByRole('button', { name: 'Predict 30d Risk' }).click();
    await expect(page.getByText('ABOVE THRESHOLD (QA REVIEW)')).toBeVisible({ timeout: 10_000 });

    // Create QA Action
    await page.getByRole('button', { name: 'Create QA Action' }).first().click();
    await expect(page.getByText('Preventive QA action created in Corrective Actions queue.')).toBeVisible();

    // Model Lab
    await page.getByRole('link', { name: 'Model Lab' }).click();
    await expect(page.getByText('Model Lab & Chronological Evaluation')).toBeVisible();
    await expect(page.getByText('0.690')).toBeVisible();
  });

  test('mobile 390px responsive layout & navigation', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');
    await expect(page.getByText('SYNTHETIC DEMO DATA:')).toBeVisible();
    await page.getByRole('button', { name: 'Toggle navigation' }).click();
    await page.getByRole('link', { name: 'Alerts' }).click();
    await expect(page.getByText('Pre-Dispatch Risk Alerts')).toBeVisible();
  });
});
