import { test, expect } from '@playwright/test';

test.beforeEach(async ({ request }) => {
  const headers = { 'X-CopyThat-Request': '1' };
  await request.post('/api/memory/clear', { headers, data: {} });
  await request.post('/api/memory/settings', { headers, data: { enabled: true, answer_reuse: true } });
});

test('memory panel saves, searches, edits, pins, toggles and forgets', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Memory', exact: true }).click();
  const panel = page.getByRole('dialog', { name: 'Memory', exact: true });
  await expect(panel).toBeVisible();
  await panel.getByLabel('New memory').fill('Priya means Priya Sharma in Platform');
  await panel.getByRole('button', { name: 'Save memory', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Remembered' })).toBeVisible();
  await expect(panel.getByRole('article').getByText('Priya means Priya Sharma in Platform', { exact: true })).toBeVisible();
  await panel.getByRole('button', { name: 'Pin memory', exact: true }).click();
  await expect(panel.getByRole('button', { name: 'Unpin memory' })).toBeVisible();
  await panel.getByRole('button', { name: 'Edit memory' }).click();
  await panel.getByLabel('Edit memory text').fill('Priya means Priya Sharma in Security');
  await panel.getByRole('button', { name: 'Save changes' }).click();
  await panel.getByLabel('Search memories').fill('Security');
  await expect(panel.getByText('Priya means Priya Sharma in Security', { exact: true })).toBeVisible();
  await panel.getByLabel('Search memories').fill('Finance');
  await expect(panel.getByText('No memories found.')).toBeVisible();
  await panel.getByLabel('Search memories').fill('');
  await panel.getByLabel('Use memory').uncheck();
  await expect(panel.getByLabel('Use memory')).not.toBeChecked();
  await panel.getByLabel('Use memory').check();
  await panel.getByLabel('Reuse checked answers').uncheck();
  await expect(panel.getByLabel('Reuse checked answers')).not.toBeChecked();
  await panel.getByLabel('Reuse checked answers').check();
  page.once('dialog', dialog => dialog.dismiss());
  await panel.getByRole('button', { name: 'Forget everything' }).click();
  await expect(panel.getByText('Priya means Priya Sharma in Security', { exact: true })).toBeVisible();
  page.once('dialog', dialog => dialog.accept());
  await panel.getByRole('button', { name: 'Forget everything' }).click();
  await expect(panel.getByText('No memories found.')).toBeVisible();
  await panel.getByLabel('New memory').fill('Delete this test fact');
  await panel.getByRole('button', { name: 'Save memory', exact: true }).click();
  await panel.getByRole('button', { name: 'Delete memory', exact: true }).click();
  await expect(panel.getByText('No memories found.')).toBeVisible();
  await panel.getByRole('button', { name: 'Close memory' }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test('explicit capture shows remembered toast and brain citation; messages can be saved', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('button', { name: 'New chat', exact: true }).first().click();
  await page.getByRole('button', { name: 'Open prompt input' }).click();
  await page.getByRole('textbox', { name: 'Prompt', exact: true }).fill('Remember I prefer metric units');
  await page.getByRole('textbox', { name: 'Prompt', exact: true }).press('Enter');
  await expect(page.getByRole('status').filter({ hasText: 'Remembered' })).toBeVisible();
  const citation = page.getByRole('button', { name: /View evidence MEM-/ }).first();
  await expect(citation).toBeVisible();
  await expect(citation.locator('svg.lucide-brain')).toBeVisible();
  await page.getByRole('button', { name: 'Remember this answer' }).click();
  await page.getByRole('button', { name: 'Remember this message' }).click();
  await page.getByRole('button', { name: 'Memory', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Memory', exact: true }).getByText('Remember I prefer metric units', { exact: true })).toBeVisible();
});
