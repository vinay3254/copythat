import {test,expect} from '@playwright/test';

test('top bar separates live and saved LLM and CopyThat usage',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  const headers={'X-CopyThat-Request':'1'};
  const session=await (await page.request.post('/api/sessions',{headers,data:{title:'Top bar usage'}})).json();
  await page.goto('/');
  await page.getByRole('navigation',{name:'Conversations',exact:true}).locator(`[data-session-id="${session.id}"]`).click();
  const llm=page.getByLabel('LLM conversation usage',{exact:true});
  const engine=page.getByLabel('CopyThat conversation usage',{exact:true});
  await expect(llm).toHaveAttribute('data-tokens','0',{timeout:3000});
  await expect(engine).toHaveAttribute('data-tokens','0');
  await page.request.post(`/api/sessions/${session.id}/ask`,{headers,data:{question:'slow-engine What is the current Orion timeout?',dataset:'company',mode:'compare',budget:3}});
  await expect.poll(async()=>Number(await engine.getAttribute('data-tokens'))).toBeGreaterThan(0);
  await expect.poll(async()=>Number(await llm.getAttribute('data-tokens')),{timeout:30000}).toBeGreaterThan(0);
  await expect.poll(async()=>(await (await page.request.get(`/api/sessions/${session.id}`)).json()).messages[0].status,{timeout:30000}).toBe('done');
  const snapshot=await (await page.request.get(`/api/sessions/${session.id}`)).json();
  const a=snapshot.messages[0].answer;
  for(const [counter,usage] of [[llm,a.long_context.result.usage],[engine,a.engine.result.usage]] as const){
    await expect(counter).toHaveAttribute('data-tokens',String(usage.total_tokens));
    await expect(counter).toHaveAttribute('data-cost',String(usage.total_cost_usd));
  }
  await page.reload();
  await page.getByRole('navigation',{name:'Conversations',exact:true}).locator(`[data-session-id="${session.id}"]`).click();
  await expect(llm).toHaveAttribute('data-tokens',String(a.long_context.result.usage.total_tokens));
  await expect(engine).toHaveAttribute('data-tokens',String(a.engine.result.usage.total_tokens));
  await page.getByRole('button',{name:'New chat',exact:true}).click();
  await expect(llm).toHaveAttribute('data-tokens','0');
  await expect(engine).toHaveAttribute('data-tokens','0');
});
