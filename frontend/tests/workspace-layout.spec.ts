import {test,expect} from '@playwright/test';

test('workspace has one entry point per action and no redundant composer mode picker',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/');
  await expect(page.getByRole('button',{name:'New chat',exact:true})).toHaveCount(1);
  await expect(page.getByRole('button',{name:/^(MCP Servers|Manage MCP servers|View connected knowledge sources)$/})).toHaveCount(1);
  await expect(page.getByRole('button',{name:'Toggle details panel'})).toHaveCount(0);
  const prompt=page.getByRole('button',{name:'Open prompt input'});
  if(await prompt.isVisible()) await prompt.click();
  await expect(page.getByRole('button',{name:/Select mode\. Current:/})).toHaveCount(0);
  await expect(page.locator('input[type="file"][accept*=".pdf"]')).toHaveCount(1);
  await page.getByRole('button',{name:'User account',exact:true}).click();
  await expect(page.getByRole('menu',{name:'Workspace settings'})).toBeVisible();
  await expect(page.getByRole('menuitem',{name:'Toggle theme'})).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('menu',{name:'Workspace settings'})).toHaveCount(0);
});

test('workspace controls remain reachable on phone without horizontal scrolling',async({page})=>{
  await page.setViewportSize({width:390,height:844});
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/');
  await expect(page.getByRole('button',{name:'MCP Servers',exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'New chat',exact:true})).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Dataset',exact:true})).toBeVisible();
  await expect(page.getByRole('group',{name:'Answer mode'})).toBeVisible();
  const devices=page.getByRole('button',{name:'Devices & approvals',exact:true});
  await expect(devices).toBeVisible();
  const deviceBox=await devices.boundingBox();
  const uploadBox=await page.getByRole('button',{name:'Upload documents or images',exact:true}).boundingBox();
  expect(deviceBox!.y+deviceBox!.height).toBeLessThan(uploadBox!.y);
  await page.getByRole('button',{name:'MCP Servers',exact:true}).click();
  await expect(page.getByRole('dialog',{name:'MCP Servers',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});


test('phone connection has one place in device settings and supports Escape',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.goto('/');
  await page.getByRole('button',{name:'Devices & approvals',exact:true}).click();
  await page.getByRole('button',{name:'Connect phone',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'Connect phone',exact:true});
  await expect(dialog).toBeVisible();
  await expect(page.getByRole('dialog',{name:'Devices and approvals',exact:true})).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
});
