import { test, expect } from '@playwright/test';

test('splash shows reveal, supports keyboard skip, and opens workspace', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Context Engine introduction' })).toBeVisible();
  await expect(page.getByRole('img', { name: '21st.dev' })).toBeVisible();
  const skip = page.getByRole('button', { name: 'Skip introduction' });
  await skip.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('region', { name: 'Context Engine introduction' })).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Workspace navigation' })).toBeVisible();
});

test('splash finishes automatically on narrow screens without WebGL', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...args: unknown[]) {
      if (kind === 'webgl2') return null;
      return Reflect.apply(original, this, [kind, ...args]);
    } as typeof original;
  });
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Context Engine introduction' })).toBeVisible();
  await expect(page.locator('.splash-reveal > span')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(page.getByRole('main')).toBeVisible();
});

test('reduced motion opens workspace promptly', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await expect(page.getByRole('navigation', { name: 'Workspace navigation' })).toBeVisible({ timeout: 2000 });
});
