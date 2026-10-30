import {test,expect} from '@playwright/test';

test('source approval appears over Sources as popup and allows connection',async({page})=>{
  const approval={id:'a'.repeat(32),action:'change_mcp_source',description:'Connect Google Drive file',requester:'laptop',expires:Date.now()/1000+300,status:'pending',local_only:true};
  let pending=false; let decided=false;
  await page.route('**/api/remote/approvals**',async route=>{
    const path=new URL(route.request().url()).pathname;
    if(route.request().method()==='POST'){ decided=true; pending=false; return route.fulfill({json:{...approval,status:'once'}}); }
    return route.fulfill({json:path.endsWith('/approvals')?{approvals:pending?[approval]:[]}:{...approval,status:decided?'once':'pending'}});
  });
  await page.route('**/api/mcp/**',route=>{
    const path=new URL(route.request().url()).pathname;
    if(path.endsWith('/selection')) {
      if(decided) return route.fulfill({json:{ok:true}});
      pending=true; return route.fulfill({status:202,json:{approval_required:approval}});
    }
    return route.fulfill({json:path.endsWith('/presets')?{presets:[]}:{sources:[{name:'gdrive',description:'Drive',enabled:true,status:'connected',selection:{provider:'gdrive'}}]}});
  });
  await page.goto('/');
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await page.getByRole('textbox',{name:'Drive file for gdrive'}).fill('demo-file');
  await page.getByRole('button',{name:'Connect file',exact:true}).click();
  const popup=page.getByRole('dialog',{name:'Approval requests',exact:true});
  await expect(popup).toBeVisible();
  await expect(page.getByRole('dialog',{name:'Devices and approvals',exact:true})).toHaveCount(0);
  await popup.getByRole('button',{name:'Allow once',exact:true}).click();
  await expect(page.getByRole('status').filter({hasText:'File connected.'})).toBeVisible();
  await expect(popup).not.toBeVisible();
});

test('connected account dropdown lists projects and fills selected project',async({page})=>{
  await page.route('**/api/mcp/**',route=>{
    const path=new URL(route.request().url()).pathname;
    return route.fulfill({json:path.endsWith('/resources')?{provider:'supabase',items:[{id:'a'.repeat(20),label:'Production',target:'a'.repeat(20),kind:'project'}],next_cursor:null}:path.endsWith('/presets')?{presets:[]}:{sources:[{name:'supabase',description:'Database',enabled:true,status:'connected',selection:{provider:'supabase',project_ref:'b'.repeat(20),schemas:['public']}}]}});
  });
  await page.goto('/');
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await page.getByRole('button',{name:'Browse account projects for supabase'}).click();
  await page.getByRole('button',{name:'Use Production'}).click();
  await expect(page.getByRole('textbox',{name:'Supabase project for supabase'})).toHaveValue('a'.repeat(20));
  await expect(page.getByRole('button',{name:'Connect project',exact:true})).toBeEnabled();
});

test('account list loads further pages and shows access errors',async({page})=>{
  let denied=false;
  await page.route('**/api/mcp/**',route=>{
    const url=new URL(route.request().url());
    if(url.pathname.endsWith('/resources')) return route.fulfill(denied?{status:400,json:{error:'Connected token cannot list this account'}}:{json:{items:url.searchParams.has('cursor')?[{id:'two',label:'Second repo',target:'owner/two',kind:'repository'}]:[{id:'one',label:'First repo',target:'owner/one',kind:'repository'}],next_cursor:url.searchParams.has('cursor')?null:'2'}});
    return route.fulfill({json:url.pathname.endsWith('/presets')?{presets:[]}:{sources:[{name:'github',description:'GitHub',enabled:true,status:'connected',extra_args:{owner:'owner',repo:'one'}}]}});
  });
  await page.goto('/');
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await page.getByRole('button',{name:'Browse account repositories for github'}).click();
  await expect(page.getByRole('button',{name:'Use First repo'})).toBeVisible();
  await page.getByRole('button',{name:'Load more repositories',exact:true}).click();
  await expect(page.getByRole('button',{name:'Use Second repo'})).toBeVisible();
  denied=true;
  await page.getByRole('button',{name:'Refresh repositories for github'}).click();
  await expect(page.getByRole('alert')).toContainText('Connected token cannot list this account');
});

test('approval can be deferred and denied from notification popup on phone',async({page})=>{
  let pending=true;let choice='';
  const approval={id:'d'.repeat(32),description:'Connect selected source',action:'change_mcp_source',requester:'laptop',expires:Date.now()/1000+300,status:'pending',local_only:false};
  await page.route('**/api/remote/approvals**',route=>{
    if(route.request().method()==='POST'){choice=route.request().postDataJSON().choice;pending=false;return route.fulfill({json:{status:'deny'}});}
    return route.fulfill({json:{approvals:pending?[approval]:[]}});
  });
  await page.setViewportSize({width:390,height:844});
  await page.goto('/');
  const popup=page.getByRole('dialog',{name:'Approval requests',exact:true});
  await expect(popup).toBeVisible();
  await popup.getByRole('button',{name:'Review approvals later'}).click();
  await expect(popup).not.toBeVisible();
  expect(choice).toBe('');
  await page.getByRole('button',{name:/^Devices & approvals/}).click();
  await expect(popup).toBeVisible();
  await popup.getByRole('button',{name:'Deny',exact:true}).click();
  await expect(popup).not.toBeVisible();
  expect(choice).toBe('deny');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
