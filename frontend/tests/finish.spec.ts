import { test, expect } from '@playwright/test';
import { formatCost } from '../src/lib/display';

test('currency uses at most five decimals and marks tiny nonzero values', () => {
  expect([0, .0000001, .00001, 1.234567].map(formatCost)).toEqual(['$0', '<$0.00001', '$0.00001', '$1.23457']);
});

// Uses tests.browser_server: only external decision/answer clients are fake.
// A slow SQL writer and a slow CopyThat writer exercise both completion orders.
for (const slow of ['sql', 'engine'] as const) {
  test(`Compare renders the fast answer while ${slow} is still running`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    await page.getByRole('group', { name: 'Answer mode' }).getByRole('button', { name: 'Compare', exact: true }).click();
    await page.getByRole('button', { name: 'Open prompt input' }).click();
    await page.getByRole('textbox').fill(`What is the Orion timeout? slow-${slow}`);
    await page.getByRole('textbox').press('Enter');
    const fastName = slow === 'sql' ? 'CopyThat' : 'Standard LLM';
    const slowName = slow === 'sql' ? 'Standard LLM' : 'CopyThat';
    const fast = page.getByRole('article').filter({ hasText: fastName });
    await expect(fast).toContainText('45 seconds');
    await expect(page.getByLabel(`${slowName} live usage`, { exact: true })).toBeVisible();
    await expect(page.getByRole('article')).toHaveCount(3);
    await expect(page.getByLabel('Session usage', { exact: true })).not.toContainText(/\$\d+\.\d{6}/);
  });
}

test('currency formatting and Kafka dataset metadata', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Dataset', { exact: true }).selectOption('kafka');
  await expect(page.getByRole('button', { name: /What is the default value of acks/ })).toBeVisible();
  await expect(page.getByText('1,035 records', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Dataset', { exact: true })).toHaveValue('kafka');
});
