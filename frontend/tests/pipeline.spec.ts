import { test, expect } from '@playwright/test';

test('pipeline opens artifact, inspects stages, replays and closes', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  const launch = page.getByRole('button', { name: 'Pipeline visualizer', exact: true });
  await launch.click();
  const dialog = page.getByRole('dialog', { name: 'Pipeline visualizer', exact: true });
  await expect(dialog).toBeVisible();
  const graph = page.frameLocator('iframe[title="CopyThat pipeline"]');
  await expect(graph.getByRole('button', { name: 'Question node' })).toBeVisible();
  await graph.getByRole('button', { name: 'Routing', exact: false }).click();
  await expect(graph.getByRole('heading', { name: 'Routing', exact: true })).toBeVisible();
  await expect(graph.getByRole('heading', { name: 'No answer selected' })).toBeVisible();
  await graph.getByRole('button', { name: 'Zoom in', exact: true }).click();
  await expect(graph.getByRole('button', { name: 'Replay unavailable' })).toBeDisabled();
  await dialog.getByRole('button', { name: 'Close pipeline visualizer' }).click();
  await expect(dialog).not.toBeVisible();
  await expect(launch).toBeFocused();
});

test('selected trace replaces sample metrics and escapes answer content', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('button', { name: 'Pipeline visualizer', exact: true }).click();
  const graph = page.frameLocator('iframe[title="CopyThat pipeline"]');
  await expect(graph.getByRole('heading', { name: 'Budgeted retrieval', exact: true })).toBeVisible();
  await page.evaluate(() => {
    document.querySelector('iframe[title="CopyThat pipeline"]')!.contentWindow!.postMessage({
      type: 'copythat:pipeline', response: {
        mode: 'engine', ambiguity: 0.1,
        result: { question: 'Where is <our> policy?', action: 'clarify', answer: '<img src=x onerror="parent.document.body.remove()">', explanation: 'Which policy?', citations: [], calls_used: 0, budget: 3, trace_id: 'test-trace', latency_s: 0.5, usage: { total_tokens: 12 } },
        ranking: [{ source: '<docs>', p_useful: 0.8, searched: false }],
        rows_read: 0, evidence: [], conflicts: [], rounds: [],
        trace: [{ type: 'ambiguity' }, { type: 'answer' }],
      },
    }, '*');
  });
  await expect(graph.getByText('Selected answer · test-trace', { exact: true })).toBeVisible();
  await graph.getByRole('button', { name: 'Routing', exact: false }).click();
  await expect(graph.locator('.rank').getByText('<docs>', { exact: true })).toBeVisible();
  await graph.getByRole('button', { name: 'Answer writer', exact: false }).click();
  await expect(graph.locator('.run-box')).toHaveText('<img src=x onerror="parent.document.body.remove()">');
  await expect(graph.locator('.run-box img')).toHaveCount(0);
  await graph.getByRole('button', { name: 'Replay selected answer' }).click();
  await expect(graph.locator('[data-node="outcome"] [data-in="clarify"]')).toHaveClass(/live/);
  await expect(graph.locator('[data-node="mcp"]')).not.toHaveClass(/live/);
  await expect(graph.locator('[data-node="retrieval"]')).not.toHaveClass(/live/);
});

test('pipeline remains usable on phone and closes with Escape', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  const launch = page.getByRole('button', { name: 'Pipeline visualizer', exact: true });
  await launch.click();
  const dialog = page.getByRole('dialog', { name: 'Pipeline visualizer', exact: true });
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate(el => el.getBoundingClientRect().width)).toBeLessThanOrEqual(390);
  await dialog.getByRole('button', { name: 'Close pipeline visualizer' }).press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(launch).toBeFocused();
});

test('pipeline follows actual live operations and switches to completed trace', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const headers = { 'X-CopyThat-Request': '1' };
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'Live pipeline' } })).json();
  await page.goto('/');
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await page.getByRole('button', { name: 'Pipeline visualizer', exact: true }).click();
  const graph = page.frameLocator('iframe[title="CopyThat pipeline"]');
  await expect(graph.getByRole('heading', { name: 'Budgeted retrieval', exact: true })).toBeVisible();
  await page.request.post(`/api/sessions/${session.id}/ask`, { headers, data: { question: 'slow-engine What is the current Orion timeout?', dataset: 'company', mode: 'engine', budget: 3 } });
  await expect(graph.getByRole('heading', { name: 'Live run' })).toBeVisible({ timeout: 20000 });
  await expect(graph.locator('[data-node="answer"]')).toHaveClass(/live/, { timeout: 20000 });
  await expect(graph.getByRole('button', { name: 'Replay unavailable' })).toBeDisabled();
  await expect(graph.getByRole('button', { name: 'Replay selected answer' })).toBeEnabled({ timeout: 20000 });
  await expect(graph.getByRole('heading', { name: 'Selected answer' })).toBeVisible();
});

test('pipeline inherits workspace colors, fonts and logo in both themes', async ({page}) => {
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/');
  await page.getByRole('button',{name:'Pipeline visualizer',exact:true}).click();
  const graph=page.frameLocator('iframe[title="CopyThat pipeline"]');
  for(const dark of [false,true]) {
    const palette=await page.evaluate(dark=>{
      document.documentElement.classList.toggle('dark',dark);
      const css=getComputedStyle(document.documentElement);
      const probe=document.createElement('span');probe.style.setProperty('transition','none','important');document.body.append(probe);
      const color=(name:string)=>{probe.style.backgroundColor=css.getPropertyValue(name);return getComputedStyle(probe).backgroundColor;};
      const result={background:color('--background'),card:color('--card'),ink:color('--foreground'),font:getComputedStyle(document.body).fontFamily};probe.remove();return result;
    },dark);
    await expect(graph.locator('.canvas')).toHaveCSS('background-color',palette.background);
    await expect(graph.locator('.side')).toHaveCSS('background-color',palette.card);
    await expect(graph.locator('body')).toHaveCSS('color',palette.ink);
    await expect(graph.locator('body')).toHaveCSS('font-family',palette.font);
    await expect(graph.locator('.brand img')).toHaveJSProperty('naturalWidth',1254);
  }
});
