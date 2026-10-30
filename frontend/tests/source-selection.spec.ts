import { test, expect } from '@playwright/test';

test('Drive file and Supabase project inputs configure selected context', async ({ page }) => {
  const posted: any[] = [];
  const sources = [
    { name:'gdrive', description:'Drive', transport:'stdio', enabled:true, status:'connected', variables:{}, selection:{ provider:'gdrive', file_id:'' } },
    { name:'supabase', description:'Database', transport:'http', enabled:true, status:'connected', variables:{}, selection:{ provider:'supabase', project_ref:'abcdefghijklmnopqrst', schemas:['public'] } },
  ];
  await page.route('**/api/mcp/**', async route => {
    if (route.request().url().endsWith('/selection')) {
      posted.push(route.request().postDataJSON());
      return route.fulfill({json:{ok:true}});
    }
    return route.fulfill({json:route.request().url().endsWith('/presets') ? {presets:[]} : {sources}});
  });
  await page.goto('/');
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await page.getByRole('textbox',{name:'Drive file for gdrive'}).fill('https://docs.google.com/document/d/demo-file/edit');
  await page.getByRole('button',{name:'Connect file',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'File connected.'})).toBeVisible();
  await expect(page.getByRole('textbox',{name:'Supabase project for supabase'})).toHaveValue('abcdefghijklmnopqrst');
  await page.getByRole('textbox',{name:'Supabase project for supabase'}).fill('https://zyxwvutsrqponmlkjihg.supabase.co');
  await page.getByRole('textbox',{name:'Schemas for supabase'}).fill('public, analytics');
  await page.getByRole('button',{name:'Connect project',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'Project connected.'})).toBeVisible();
  expect(posted).toEqual([
    {name:'gdrive',target:'https://docs.google.com/document/d/demo-file/edit'},
    {name:'supabase',target:'https://zyxwvutsrqponmlkjihg.supabase.co',schemas:'public, analytics'},
  ]);
});

test('failed source connection shows error without success', async ({page}) => {
  await page.route('**/api/mcp/**',route=>route.fulfill({json:route.request().url().endsWith('/selection') ? {ok:false,error:'MCP file access denied'} : route.request().url().endsWith('/presets') ? {presets:[]} : {sources:[{name:'gdrive',description:'Drive',enabled:true,status:'connected',selection:{provider:'gdrive'}}]}}));
  await page.goto('/');
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await page.getByRole('textbox',{name:'Drive file for gdrive'}).fill('missing-file');
  await page.getByRole('button',{name:'Connect file',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('MCP file access denied');
  await expect(page.getByText('File connected.',{exact:false})).toHaveCount(0);
});
