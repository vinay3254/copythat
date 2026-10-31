import { test, expect } from '@playwright/test';

test('local login is reachable before device authentication and survives reload', async ({page}) => {
  page.on('pageerror', error => console.log('Browser error:', error.message));
  const config = await (await page.request.get('/api/auth/config')).json();
  test.skip(!config.auth_required || !config.dev_login_allowed, 'Requires local server with login enabled');
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/');
  await expect(page.getByRole('heading',{name:'Sign in to CopyThat'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Pair CopyThat'})).toHaveCount(0);
  await page.getByPlaceholder('Name (optional)').fill('Login regression check');
  await page.getByRole('button',{name:'Dev Login',exact:true}).click();
  await expect(page.getByRole('button',{name:'MCP Servers',exact:true})).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button',{name:'MCP Servers',exact:true})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Pair CopyThat'})).toHaveCount(0);
});
