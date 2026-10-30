// Run against `python -m cse.web`: CSE_BROWSER_URL defaults to localhost:8600.
import { test, expect } from '@playwright/test';
const base = process.env.CSE_BROWSER_URL || 'http://127.0.0.1:8612';
test('modes persist, Compare answers and SQL queries are inspectable', async ({ page }) => {
  page.setDefaultTimeout(15000);
  await page.goto(base);
  const modes = page.getByRole('group', { name: 'Answer mode' });
  await modes.getByRole('button', { name: 'Compare', exact: true }).click();
  await page.reload();
  await expect(modes.getByRole('button', { name: 'Compare', exact: true })).toHaveAttribute('aria-pressed', 'true');
  const input = page.getByRole('textbox');
  if (!(await input.isVisible())) await page.getByRole('button', { name: 'Open prompt input' }).click();
  await input.fill('Who is Aisha Chen in Security and what did they work on?');
  await input.press('Enter');
  await expect(page.locator('.compare-grid')).toBeVisible();
  await expect(page.locator('.answer-message')).toHaveCount(2, { timeout: 240000 });
  await expect(page.locator('.answer-message').filter({ hasText: 'Standard LLM' })).toBeVisible();
  const sqlCard = page.locator('.answer-message').filter({ hasText: 'Standard LLM' });
  await expect(page.locator('.answer-metrics')).toHaveCount(2);
  for (const card of [sqlCard, page.locator('.answer-message').filter({ hasText: 'Context Engine' })]) {
    await expect(card.locator('.answer-metrics')).toContainText(/\d[\d,]* tokens · \$\d+\.\d{5}/);
    const trigger = card.getByRole('button', { name: 'Token and cost usage; expand for breakdown' });
    await trigger.hover();
    await expect(card.locator('.usage-popover')).toBeVisible();
    await expect(card.locator('.usage-popover')).toContainText('Decisions');
    await expect(card.locator('.usage-popover')).toContainText('Input');
    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
  }
  await expect(page.locator('.usage-comparison')).toBeVisible();
  await sqlCard.getByRole('button', { name: 'Explore details' }).click();
  await page.getByRole('tab', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('tabpanel')).toContainText('Usage');
  await expect(page.getByRole('tabpanel')).toContainText('Decisions');
  await page.getByRole('tab', { name: 'Queries', exact: true }).click();
  await expect(page.getByRole('tabpanel')).toContainText('SELECT');
  await page.getByRole('button', { name: 'Close panel', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(modes).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('mode changes preserve typed draft and reduced motion remains usable', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(base);
  await page.getByRole('button', { name: 'Open prompt input' }).click();
  await page.getByRole('textbox').fill('Keep this draft');
  await page.getByRole('group', { name: 'Answer mode' }).getByRole('button', { name: 'Standard LLM', exact: true }).click();
  await expect(page.getByRole('textbox')).toHaveValue('Keep this draft');
});
