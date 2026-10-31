import { test, expect } from '@playwright/test';

// Deterministic UI tests: the HTTP/SSE contracts are exercised against the real
// server by test_remote.py; here browser permissions and viewport behavior are fake.
test('phone pairing removes invitation from URL and displays matching code', async ({ page }) => {
  await page.route('**/api/remote/pair/request', route => route.fulfill({ json: { id: 'a'.repeat(32), code: 'ABCD2345', expires: Date.now() / 1000 + 600 } }));
  await page.route('**/api/remote/pair/claim', route => route.fulfill({ json: { status: 'pending' } }));
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/#pair=ephemeral-invitation');
  await expect(page.getByRole('heading', { name: 'Pair CopyThat' })).toBeVisible();
  await expect(page.getByText('ABCD2345')).toBeVisible();
  await expect(page).not.toHaveURL(/pair=/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test('laptop displays pairing and action requests in mobile approval popup', async ({ page }) => {
  let pending = true;
  let allow = false;
  await page.route('**/api/remote/whoami', route => route.fulfill({ json: { local: true, device: 'laptop', mute: false } }));
  await page.route('**/api/sessions', route => route.fulfill({ json: { sessions: [] } }));
  await page.route('**/api/remote/pair/pending', route => route.fulfill({ json: { pending: pending ? [{ id: 'b'.repeat(32), code: 'ABCD6789', name: 'Phone', expires: Date.now() / 1000 + 600 }] : [] } }));
  await page.route('**/api/remote/devices', route => route.fulfill({ json: { devices: [] } }));
  await page.route('**/api/remote/approvals', route => route.fulfill({ json: { approvals: [{ id: 'c'.repeat(32), action: 'delete_upload', description: 'Delete policy.txt', requester: 'laptop', expires: Date.now() / 1000 + 300, local_only: false }] } }));
  await page.route('**/api/remote/pair/decide', async route => { allow = route.request().postDataJSON().allow; pending = false; await route.fulfill({ json: { ok: true } }); });
  await page.route('**/api/remote/approvals/*', async route => { expect(route.request().headers()['x-copythat-request']).toBe('1'); await route.fulfill({ json: { status: 'deny' } }); });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  const dialog = page.getByRole('dialog', { name: 'Approval requests' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText('ABCD6789')).toBeVisible();
  await dialog.getByRole('button', { name: 'Approve device', exact: true }).click();
  expect(allow).toBe(true);
  await expect(dialog.getByText('Delete policy.txt')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Allow once' })).toBeVisible();
  await expect(page.getByRole('dialog', { name: 'Devices and approvals' })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await dialog.getByRole('button', { name: 'Review approvals later', exact: true }).click();
  await expect(dialog).not.toBeVisible();
});

test('unpaired browser sees pairing instructions and no session content', async ({ page }) => {
  await page.route('**/api/remote/whoami', route => route.fulfill({ status: 401, json: { error: 'Pair device' } }));
  await page.goto('/');
  await expect(page.getByText('On the laptop, open Connect phone and scan its pairing QR code.')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Message' })).toHaveCount(0);
});

test('paired phone and laptop share the live session and retain answers on reload', async ({ page, browser, baseURL }) => {
  const headers = { 'X-CopyThat-Request': '1' };
  const session = await (await page.request.post('/api/sessions', { headers, data: { title: 'Browser sync verification' } })).json();
  const network = await (await page.request.get('/api/network')).json();
  const link = new URLSearchParams(new URL(network.active_url).hash.slice(1)).get('pair');
  const phoneContext = await browser.newContext({ baseURL, viewport: { width: 375, height: 812 }, extraHTTPHeaders: { 'X-Forwarded-For': 'simulated-phone' } });
  try {
    const pending = await (await phoneContext.request.post('/api/remote/pair/request', { headers, data: { link } })).json();
    expect(pending.code).toHaveLength(8);
    expect((await page.request.post('/api/remote/pair/decide', { headers, data: { id: pending.id, code: pending.code, allow: true } })).ok()).toBe(true);
    expect((await (await phoneContext.request.post('/api/remote/pair/claim', { headers, data: { id: pending.id } })).json()).status).toBe('paired');
    const cookies = await phoneContext.cookies();
    expect(cookies.find(c => c.name === 'cse_device')?.httpOnly).toBe(true);
    const phone = await phoneContext.newPage();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await phone.emulateMedia({ reducedMotion: 'reduce' });
    await Promise.all([page.goto('/'), phone.goto('/')]);
    for (const p of [page, phone]) {
      if (await p.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await p.getByRole('button', { name: 'Open sidebar', exact: true }).click();
      await p.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
    }
    await expect(page.getByText('Phone connected', { exact: true })).toBeVisible();
    await page.request.post('/api/sessions/' + session.id + '/ask', { headers, data: { question: 'What is the current Orion timeout?', dataset: 'company', mode: 'engine', budget: 2 } });
    await expect(phone.getByText('Laptop · What is the current Orion timeout?', { exact: true })).toBeVisible();
    for (const p of [page, phone]) await expect(p.getByRole('button', { name: 'Explore details' })).toBeVisible({ timeout: 20000 });
    await phone.reload();
    if (await phone.getByRole('button', { name: 'Open sidebar', exact: true }).isVisible()) await phone.getByRole('button', { name: 'Open sidebar', exact: true }).click();
    await phone.getByRole('navigation', { name: 'Conversations', exact: true }).locator(`[data-session-id="${session.id}"]`).click();
    await expect(phone.getByRole('button', { name: 'Explore details' })).toBeVisible();
    expect(await phone.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  } finally {
    await phoneContext.close();
  }
});

test('notifications show a badge and background browser notice, then honor mute', async ({ page }) => {
  await page.addInitScript(() => {
    const notices: string[] = [];
    (window as any).testNotices = notices;
    class FakeNotification {
      static permission = 'granted';
      static requestPermission() { return Promise.resolve('granted'); }
      constructor(_title: string, options: { body: string }) { notices.push(options.body); }
    }
    (window as any).Notification = FakeNotification;
    Object.defineProperty(document, 'hidden', { get: () => true });
  });
  await page.route('**/api/remote/whoami', route => route.fulfill({ json: { local: true, device: 'laptop', mute: false } }));
  await page.route('**/api/sessions', route => route.fulfill({ json: { sessions: [] } }));
  await page.route('**/api/remote/approvals', route => route.fulfill({ json: { approvals: [] } }));
  await page.route('**/api/remote/pair/pending', route => route.fulfill({ json: { pending: [] } }));
  await page.route('**/api/remote/devices', route => route.fulfill({ json: { devices: [] } }));
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Devices & approvals' })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new CustomEvent('copythat-notification', { detail: 'Your answer is ready' })));
  await expect(page.getByRole('status').filter({ hasText: 'Your answer is ready' })).toBeVisible();
  await expect(page.getByLabel('Unread notifications')).toHaveText('1');
  expect(await page.evaluate(() => (window as any).testNotices)).toEqual(['Your answer is ready']);
  await page.getByRole('button', { name: 'Devices & approvals' }).click();
  await page.getByLabel('Mute notifications on this device').check();
  await page.evaluate(() => window.dispatchEvent(new CustomEvent('copythat-notification', { detail: 'Muted message' })));
  await expect(page.getByText('Muted message')).toHaveCount(0);
  expect(await page.evaluate(() => (window as any).testNotices)).toHaveLength(1);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Devices and approvals' })).not.toBeVisible();
});
