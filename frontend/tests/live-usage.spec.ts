import { test, expect, type Page } from '@playwright/test';

async function ask(page: Page, question: string) {
  const input = page.getByRole('textbox');
  if (!(await input.isVisible())) await page.getByRole('button', { name: 'Open prompt input' }).click();
  await input.fill(question);
  await input.press('Enter');
}

test('Compare streams increasing counters and keeps session totals through new questions', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('group', { name: 'Answer mode' }).getByRole('button', { name: 'Compare', exact: true }).click();
  await ask(page, 'What is the current Orion timeout?');
  for (const name of ['Context Engine', 'Standard LLM']) {
    const counter = page.getByLabel(`${name} live usage`, { exact: true });
    await expect(counter).toBeVisible();
    await expect(counter).not.toHaveAttribute('data-tokens', '0');
    const first = Number(await counter.getAttribute('data-tokens'));
    // Store the observed intermediate value, then compare it to the final usage.
    await page.evaluate(({ name, first }) => { (window as any)[name] = first; }, { name, first });
  }
  await expect(page.locator('.answer-message')).toHaveCount(2);
  await expect(page.locator('.usage-comparison')).toBeVisible();
  for (const name of ['Context Engine', 'Standard LLM']) {
    const card = page.locator('.answer-message').filter({ hasText: name });
    const tokens = Number(await card.locator('[data-total-tokens]').getAttribute('data-total-tokens'));
    expect(tokens).toBeGreaterThan(await page.evaluate(name => (window as any)[name], name));
    expect(Number(await card.locator('[data-total-cost]').getAttribute('data-total-cost'))).toBeGreaterThan(0);
  }
  const session = page.getByLabel('Session usage', { exact: true });
  const firstSession = Number(await session.getAttribute('data-tokens'));
  expect(firstSession).toBeGreaterThan(0);
  const cardTotals = await page.locator('[data-total-tokens]').evaluateAll(cards => cards.reduce((sum, card) => sum + Number(card.getAttribute('data-total-tokens')), 0));
  expect(firstSession).toBe(cardTotals);
  await page.getByRole('group', { name: 'Answer mode' }).getByRole('button', { name: 'Context Engine', exact: true }).click();
  await ask(page, 'Who is Priya Sharma?');
  await expect(page.locator('.answer-message')).toHaveCount(3);
  const clarify = page.locator('.answer-message').last();
  await expect(clarify).toContainText('Lead Engineer on Platform');
  await expect(clarify).toContainText('Senior Engineer on Analytics');
  await expect(clarify.locator('.gold-marker')).toContainText('Matches expected answer');
  await expect(clarify.locator('.whitespace-pre-wrap')).not.toContainText(/P-\d+/);
  expect(Number(await session.getAttribute('data-tokens'))).toBeGreaterThan(firstSession);
  await expect(page.locator('body')).not.toContainText(/Jev|TypeSafe|OpenRouter|Gemini|GPT|Claude|OmniRoute/i);
  await page.getByRole('button', { name: 'Start new chat', exact: true }).click();
  await expect(session).toHaveAttribute('data-tokens', '0');
  await expect(page.locator('.answer-message')).toHaveCount(0);
});

test('375px offline assets, keyboard controls and contrast in both themes', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const external: string[] = [];
  page.on('request', request => { if (!request.url().startsWith('http://127.0.0.1:') && !request.url().startsWith('data:')) external.push(request.url()); });
  await page.goto('/');
  for (let theme = 0; theme < 2; theme++) {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    const ratios = await page.evaluate(() => {
      const css = getComputedStyle(document.documentElement);
      function rgb(value: string) {
        const probe = document.createElement('span'); probe.style.color = value; document.body.append(probe);
        const result = getComputedStyle(probe).color.match(/[\d.]+/g)!.slice(0, 3).map(Number); probe.remove(); return result;
      }
      function luminance(color: number[]) { return color.map(v => { const c = v / 255; return c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0); }
      const bg = luminance(rgb(css.getPropertyValue('--background')));
      return ['--foreground', '--muted-foreground', '--ok', '--info', '--warn', '--bad'].map(key => { const fg = luminance(rgb(css.getPropertyValue(key))); return (Math.max(bg, fg) + .05) / (Math.min(bg, fg) + .05); });
    });
    for (const ratio of ratios) expect(ratio).toBeGreaterThanOrEqual(4.5);
    await page.getByRole('button', { name: 'Toggle theme', exact: true }).filter({ visible: true }).click();
  }
  await page.getByRole('button', { name: 'Open prompt input' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('textbox')).toBeVisible();
  expect(external).toEqual([]);
});
