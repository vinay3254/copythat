import type { ActivityStep, AskResponse, CompareResponse, Mode } from './api';
export type Approval = { id: string; action: string; description: string; requester: string; expires: number; status: string; local_only: boolean };
export type RemoteMessage = { id: string; device: string; request: { question: string; mode: Mode; dataset?: string }; status: string; live: Record<string, { name?: string; text?: string; total_tokens?: number; total_cost_usd?: number; response?: AskResponse; steps?: ActivityStep[] }>; answer?: AskResponse | CompareResponse };
export type RemoteSession = { id: string; title: string; messages: RemoteMessage[]; sequence: number };

export async function get<T>(url: string): Promise<T> {
  const r = await fetch(url, { cache: 'no-store' });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
export async function waitApproval(approval: Approval): Promise<string> {
  window.dispatchEvent(new CustomEvent('copythat-approval'));
  while (Date.now() < approval.expires * 1000) {
    await new Promise(resolve => setTimeout(resolve, 750));
    const a = await get<Approval>('/api/remote/approvals/' + approval.id);
    if (a.status === 'once') return a.id;
    if (a.status !== 'pending') throw new Error('Action denied or expired');
  }
  throw new Error('Approval expired');
}
export async function remotePost<T = unknown>(url: string, body: unknown): Promise<T> {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CopyThat-Request': '1' }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  if (data.approval_required) {
    const approval_id = await waitApproval(data.approval_required);
    return remotePost(url, { ...(body as object), approval_id });
  }
  return data;
}
