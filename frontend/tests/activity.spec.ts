import { test, expect } from '@playwright/test';

const headers = { 'X-CopyThat-Request': '1' };

test('activity exposes live operations, keeps results and survives reload', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'Activity test' } })).json();
  await page.goto('/');
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await page.request.post(`/api/sessions/${session.id}/ask`, { headers, data: { question: 'slow-engine What is the current Orion timeout?', dataset: 'company', mode: 'engine', budget: 3 } });
  const activity = page.getByRole('region', { name: 'Answer activity' });
  await expect(activity.getByRole('button', { name: /Writing the answer/ })).toBeVisible({ timeout: 20000 });
  await expect(activity.getByRole('list', { name: 'Execution steps' })).toBeVisible();
  const search = activity.locator('details').filter({ hasText: 'Searching tickets' }).first();
  await search.locator('summary').click();
  await expect(search.getByText(/records returned/)).toBeVisible();
  await page.reload();
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await expect(page.getByRole('button', { name: 'Explore details' })).toBeVisible({ timeout: 20000 });
  const saved = page.getByRole('region', { name: 'Answer activity' });
  const summary = saved.getByRole('button', { name: /Activity complete/ });
  await expect(summary).toHaveAttribute('aria-expanded', 'false');
  await summary.click();
  await expect(saved.getByRole('list', { name: 'Execution steps' })).toBeVisible();
  await expect(saved.getByText('Searching tickets', { exact: true }).first()).toBeVisible();
  await saved.locator('details').filter({ hasText: 'Writing the answer' }).first().locator('summary').click();
  await expect(saved.getByText(/Answer drafted with/)).toBeVisible();
});

test('compare keeps activity separate for both models on phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'Compare activity' } })).json();
  await page.goto('/');
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await page.request.post(`/api/sessions/${session.id}/ask`, { headers, data: { question: 'What is the current Orion timeout?', dataset: 'company', mode: 'compare', budget: 2 } });
  await expect(page.getByRole('button', { name: 'Explore details' })).toHaveCount(2, { timeout: 20000 });
  await expect.poll(async () => (await (await page.request.get(`/api/sessions/${session.id}`)).json()).messages[0].status).toBe('done');
  const logs = page.getByRole('region', { name: 'Answer activity' });
  await expect(logs).toHaveCount(2);
  for (const log of await logs.all()) {
    await log.getByRole('button').click();
    await expect(log.getByRole('list', { name: 'Execution steps' })).toBeVisible();
  }
  await expect(logs.first().getByText('Preparing all records', { exact: true })).toBeVisible();
  await expect(logs.last().getByText('Searching tickets', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
