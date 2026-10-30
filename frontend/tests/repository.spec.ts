import { test, expect } from '@playwright/test';

test('GitHub card accepts repository URL and shows fetch progress and file count', async ({ page }) => {
  let status: any;
  let posted: any;
  let polls = 0;
  const source: any = { name: 'github', description: 'Connected GitHub', transport: 'http', enabled: true,
    status: 'connected', extra_args: { owner: 'old', repo: 'project', path: 'README.md' }, variables: {} };
  await page.route('**/api/mcp/**', async route => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith('/repository')) {
      if (route.request().method() === 'POST') {
        posted = route.request().postDataJSON();
        status = { state: 'fetching', owner: 'team', repo: 'project', files: 0, current: 'Repository root' };
      } else if (++polls >= 2) {
        status = { state: 'ready', owner: 'team', repo: 'project', files: 17, skipped: 2, commit: 'a'.repeat(40) };
        source.repository = status; source.status = 'indexed';
      }
      return route.fulfill({ json: { repository: status } });
    }
    if (url.pathname.endsWith('/presets')) return route.fulfill({ json: { presets: [] } });
    return route.fulfill({ json: { sources: [source] } });
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'MCP Servers', exact: true }).click();
  const input = page.getByRole('textbox', { name: 'Repository for github' });
  await expect(input).toHaveValue('old/project');
  await input.fill('https://github.com/team/project');
  await page.getByRole('button', { name: 'Fetch repository', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Fetching repository…' })).toBeDisabled();
  await expect(page.getByRole('status').filter({ hasText: 'Repository ready' })).toContainText('17 source files');
  expect(posted).toEqual({ name: 'github', repository: 'https://github.com/team/project' });
  await expect(input).toBeEnabled();
});
