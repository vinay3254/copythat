import { test, expect } from '@playwright/test';
import { existsSync } from 'node:fs';

test('scanned G1 PDF uploads through file picker without a vision service', async ({ page }) => {
  test.skip(!existsSync('/home/vinay/Downloads/G1.pdf'), 'local sample unavailable');
  await page.goto('/');
  await page.locator('input[type="file"][accept*=".pdf"]').first().setInputFiles('/home/vinay/Downloads/G1.pdf');
  await expect(page.getByRole('status').filter({ hasText: 'Reading G1.pdf' })).toBeVisible();
  await expect(page.getByText(/Added G1.pdf \(\d+ parts\)/)).toBeVisible({ timeout: 60000 });
  const files = (await (await page.request.get('/api/uploads')).json()).files;
  expect(files.find((file: {name: string}) => file.name === 'G1.pdf').chunks).toBeGreaterThanOrEqual(5);
});

test('files can be dropped and pasted into composer', async ({ page }) => {
  await page.goto('/');
  const dropped = await page.evaluateHandle(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(['Release freeze starts December 1.'], 'drop-policy.txt', { type: 'text/plain' }));
    return transfer;
  });
  await page.locator('.engine-prompt').dispatchEvent('drop', { dataTransfer: dropped });
  await expect(page.getByText(/Added drop-policy.txt/)).toBeVisible();
  const pasted = await page.evaluateHandle(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(['On-call handover happens at 09:00.'], 'pasted-policy.txt', { type: 'text/plain' }));
    return transfer;
  });
  await page.evaluate(transfer => { document.querySelector('.engine-prompt')!.dispatchEvent(new ClipboardEvent('paste', { clipboardData: transfer, bubbles: true, cancelable: true })); }, pasted);
  await expect(page.getByText(/Added pasted-policy.txt/)).toBeVisible();
});

test('missing PDF asks for upload with no model tokens in Compare', async ({ page }) => {
  const headers = { 'X-CopyThat-Request': '1' };
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'Missing PDF' } })).json();
  await page.goto('/');
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await page.request.post(`/api/sessions/${session.id}/ask`, { headers, data: { question: 'Summarize missing-file.pdf', dataset: 'kafka', mode: 'compare' } });
  await expect(page.getByText(/Upload missing-file.pdf first/)).toHaveCount(2);
  const snap = (await (await page.request.get(`/api/sessions/${session.id}`)).json()).messages[0];
  for (const result of Object.values(snap.answer) as any[]) {
    expect(result.result.usage.total_tokens).toBe(0);
    expect(result.result.calls_used).toBe(0);
  }
});

test('PDF briefing ignores unrelated Kafka corpus in both modes', async ({ page }) => {
  test.skip(!existsSync('/home/vinay/Downloads/G1.pdf'), 'local sample unavailable');
  const headers = { 'X-CopyThat-Request': '1' };
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'PDF briefing' } })).json();
  await page.goto('/');
  if (await page.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await page.getByRole('button', { name: 'Open sidebar', exact: true }).click();
  await page.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
  await page.request.post(`/api/sessions/${session.id}/ask`, { headers, data: { question: 'give me a briefing about G1.pdf', dataset: 'kafka', mode: 'compare' } });
  await expect(page.getByRole('button', { name: 'Explore details' })).toHaveCount(2, { timeout: 20000 });
  await expect.poll(async () => (await (await page.request.get(`/api/sessions/${session.id}`)).json()).messages[0].status).toBe('done');
  const { answer } = (await (await page.request.get(`/api/sessions/${session.id}`)).json()).messages[0];
  expect(answer.engine.result.action).toBe('answered');
  expect(answer.long_context.result.action).toBe('answered');
  expect(answer.engine.ranking.map((row: {source: string}) => row.source)).toEqual(['uploads']);
  expect(answer.long_context.rows_read).toBe(10);
  expect(answer.engine.result.citations.every((id: string) => id.startsWith('U-G1-'))).toBe(true);
});
