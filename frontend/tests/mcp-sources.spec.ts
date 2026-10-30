import { test, expect } from '@playwright/test';

// External MCP/model calls are handled by in-process Python tests. This exercises
// the management UI against the documented API contract without external traffic.
test('Sources manages presets, environment references and server lifecycle', async ({ page }) => {
  let sources: any[] = [];
  const preset = { name: 'github', description: 'Repository issues', enabled: false,
    transport: 'stdio', command: 'docker', args: ['run', '-i', '--rm', 'ghcr.io/github/github-mcp-server'],
    env: { GITHUB_PERSONAL_ACCESS_TOKEN: '${GITHUB_PERSONAL_ACCESS_TOKEN}' },
    variables: { GITHUB_PERSONAL_ACCESS_TOKEN: false } };
  await page.route('**/api/mcp/**', async route => {
    const path = new URL(route.request().url()).pathname;
    const body = route.request().method() === 'POST' ? route.request().postDataJSON() : null;
    if (path.endsWith('/presets')) return route.fulfill({ json: { presets: [preset] } });
    if (path.endsWith('/test')) return route.fulfill({ json: { ok: true, tool_used: 'search_issues', preview: [{ text: 'Found issue' }] } });
    if (path.endsWith('/delete')) sources = sources.filter(s => s.name !== body.name);
    else if (body) sources = [{ ...body, variables: preset.variables, status: 'needs token' }];
    return route.fulfill({ json: { sources } });
  });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('button', { name: 'MCP Servers', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Add server', exact: true }).click();
  await dialog.getByRole('combobox', { name: 'Preset', exact: true }).selectOption('github');
  await expect(dialog.getByText('GITHUB_PERSONAL_ACCESS_TOKEN: not set', { exact: true })).toBeVisible();
  const env = dialog.getByLabel('Environment: server variable → process variable name');
  await env.fill('{"GITHUB_PERSONAL_ACCESS_TOKEN":"not-a-variable-name!"}');
  await dialog.getByRole('button', { name: 'Save source' }).click();
  expect(await dialog.getByRole('textbox', { name: 'GITHUB_PERSONAL_ACCESS_TOKEN environment variable', exact: true }).evaluate((input: HTMLInputElement) => input.validity.valid)).toBe(false);
  expect(sources).toHaveLength(0);
  await env.fill('{"GITHUB_PERSONAL_ACCESS_TOKEN":"GITHUB_PERSONAL_ACCESS_TOKEN"}');
  await dialog.getByRole('button', { name: 'Save source' }).click();
  await dialog.getByText('Manage connection', { exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Enable', exact: true })).toBeVisible();
  expect(sources[0].env.GITHUB_PERSONAL_ACCESS_TOKEN).toBe('${GITHUB_PERSONAL_ACCESS_TOKEN}');
  await dialog.getByRole('button', { name: 'Test', exact: true }).click();
  await expect(dialog.getByRole('status')).toContainText('Found issue');
  await dialog.getByRole('button', { name: 'Enable', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Disable', exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Remove', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Enable', exact: true })).toHaveCount(0);
});

test('MCP answers label citation chips and show the called tool in details', async ({ page }) => {
  const id = 'GH-github-1234-abcd1234';
  const usage = { decision: { tokens_in: 0, tokens_out: 0, cost_usd: 0 },
    answer: { tokens_in: 0, tokens_out: 0, cost_usd: 0, estimated: false }, total_tokens: 0, total_cost_usd: 0 };
  const data = {
    mode: 'engine', sql: [], rows_read: 1,
    result: { question: 'Issue status?', action: 'answered', answer: `Issue 1234 is fixed. [${id}]`, citations: [id],
      explanation: '', calls_used: 1, budget: 1, cost_usd: 0, usage, latency_s: .02, trace_id: 'mcp-ui-test' },
    ambiguity: .1, thresholds: { ambiguity: .9, floor: .15 }, ranking: [], rounds: [], history: [], conflicts: [],
    fallbacks: 0, jev_disabled: false, comparisons: [],
    records: { [id]: { source: 'github', kind: 'mcp' } },
    evidence: [{ id, source: 'github', date: '', relevance: 3, directness: 3, authority: .8, freshness: 1,
      credibility: .8, p_support: .9, status: 'cited', text: 'Issue fixed. Source: https://example.org/1234' }],
    trace: [{ id: 'e0', seq: 0, parent: null, type: 'mcp_call', server: 'github', tool: 'search_issues', args: { query: 'fixed' }, rows: 1, ms: 12, error: null }],
  };
  await page.route('**/api/ask/stream', route => route.fulfill({ contentType: 'text/event-stream', body: `event: done\ndata: ${JSON.stringify(data)}\n\n` }));
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.getByRole('group', { name: 'Answer mode' }).getByRole('button', { name: 'CopyThat', exact: true }).click();
  await page.getByRole('button', { name: 'Open prompt input' }).click();
  const prompt = page.getByRole('textbox');
  await prompt.fill('Issue status?');
  await prompt.press('Enter');
  await expect(page.getByRole('button', { name: `View evidence ${id}` })).toHaveText('github · #1234');
  await page.getByRole('button', { name: `View evidence ${id}` }).click();
  await page.getByRole('tab', { name: 'Trace', exact: true }).click();
  await expect(page.getByText('MCP · github · search_issues · 1 rows · 12 ms', { exact: true })).toBeVisible();
});
