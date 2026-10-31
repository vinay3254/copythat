import { createPortal } from 'react-dom';
import { Smartphone } from 'lucide-react';
import { ApprovalPopup } from '@/components/ApprovalPopup';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { get, remotePost, type Approval } from '@/lib/remote';

type Identity = { local: boolean; device: string; mute: boolean };
type Device = { id: string; name: string; paired_at: number; last_seen: number; ip: string; revoked: boolean; mute: boolean };
type Pending = { id: string; code: string; name: string; expires: number };
let pairingRequest: Promise<Pending> | null = null;

/** True when the server answered and said no, as opposed to being unreachable or restarting. */
export function isRefusal(error: unknown) {
  return error instanceof Error && /^HTTP 40[13]$/.test(error.message);
}

export function RemoteGate({ children }: { children: ReactNode }) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [note, setNote] = useState('Connecting to CopyThat…');
  useEffect(() => {
    let active = true;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const link = new URLSearchParams(location.hash.slice(1)).get('pair');
    if (link && !pairingRequest) {
      history.replaceState(null, '', location.pathname);
      pairingRequest = remotePost<Pending>('/api/remote/pair/request', { link });
    }
    if (pairingRequest) {
      pairingRequest.then(p => { if (active) { setPending(p); setNote('Compare this code with the laptop, then approve there.'); } }).catch(() => { if (active) setNote('Pairing link expired or rate limited. Open a fresh link from the laptop.'); });
    } else {
      // Only a refusal means this device is not paired; a restarting server just needs another try.
      const check = () => get<Identity>('/api/remote/whoami').then(i => { if (active) setIdentity(i); }).catch((e: unknown) => {
        if (!active) return;
        if (isRefusal(e)) setNote('On the laptop, open Connect phone and scan its pairing QR code.');
        else { setNote('Reconnecting to CopyThat…'); retry = setTimeout(check, 2000); }
      });
      void check();
    }
    return () => { active = false; clearTimeout(retry); };
  }, []);
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(() => {
      if (Date.now() >= pending.expires * 1000) { clearInterval(timer); setNote('Pairing expired. Get a fresh link from the laptop.'); return; }
      remotePost<{ status: string }>('/api/remote/pair/claim', { id: pending.id }).then(out => {
        if (out.status === 'paired') location.reload();
        if (out.status === 'denied') { clearInterval(timer); setNote('Pairing denied on the laptop.'); }
      }).catch(() => { clearInterval(timer); setNote('Pairing expired. Get a fresh link from the laptop.'); });
    }, 1000);
    return () => clearInterval(timer);
  }, [pending]);
  const waiting = note === 'Connecting to CopyThat…' || note === 'Reconnecting to CopyThat…';
  if (!identity) return <main className="pair-screen"><h1>{waiting ? 'CopyThat' : 'Pair CopyThat'}</h1><p role="status">{note}</p>{pending && <strong className="pair-code">{pending.code}</strong>}</main>;
  return <>{children}<RemotePanel identity={identity} /></>;
}

function RemotePanel({ identity }: { identity: Identity }) {
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [pending, setPending] = useState<Pending[]>([]);
  const [devices, setDevices] = useState<Device[]>([]);
  const [open, setOpen] = useState(false);
  const [requestsOpen, setRequestsOpen] = useState(false);
  const [controlsHost,setControlsHost]=useState<HTMLElement|null>(null);
  useEffect(()=>{
    const update=()=>setControlsHost(document.getElementById('workspace-device-controls'));
    update();
    const observer=new MutationObserver(update);
    observer.observe(document.body,{childList:true,subtree:true});
    return ()=>observer.disconnect();
  },[]);
  const [mute, setMute] = useState(identity.mute || localStorage.getItem('cse.mute') === '1');
  const [toast, setToast] = useState('');
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState('');
  const seen = useRef(new Set<string>());
  const sheet = useRef<HTMLElement>(null);
  const modal = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (open && modal.current && !modal.current.open) modal.current.showModal(); }, [open]);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setOpen(false); return; }
      if (e.key !== 'Tab') return;
      const controls = Array.from(sheet.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input, select, a[href]') || []);
      const first = controls[0], last = controls[controls.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [open]);
  const [audit, setAudit] = useState<{ action: string; decision: string; at: number }[]>([]);
  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const a = await get<{ approvals: Approval[] }>('/api/remote/approvals');
        if (!active) return;
        setApprovals(a.approvals);
        if (identity.local) {
          const [p, d] = await Promise.all([get<{ pending: Pending[] }>('/api/remote/pair/pending'), get<{ devices: Device[] }>('/api/remote/devices')]);
          if (!active) return;
          setPending(p.pending); setDevices(d.devices);
        }
      } catch { /* A reconnect will recover; no credential details in logs. */ }
    };
    void refresh();
    const timer = setInterval(refresh, 1000);
    const requested = () => { setRequestsOpen(true); void refresh(); };
    window.addEventListener('copythat-approval', requested);
    return () => { active = false; clearInterval(timer); window.removeEventListener('copythat-approval', requested); };
  }, [identity.local]);
  useEffect(() => {
    const announce = (e: Event) => {
      const text = (e as CustomEvent<string>).detail;
      if (mute) return;
      setToast(text); setUnread(n => n + 1);
      if (document.hidden && 'Notification' in window && Notification.permission === 'granted') new Notification('CopyThat', { body: text });
    };
    window.addEventListener('copythat-notification', announce);
    return () => window.removeEventListener('copythat-notification', announce);
  }, [mute]);
  useEffect(() => {
    for (const item of [...approvals, ...pending]) {
      if (!seen.current.has(item.id)) {
        seen.current.add(item.id); setRequestsOpen(true);
        window.dispatchEvent(new CustomEvent('copythat-notification', { detail: 'CopyThat needs your approval' }));
      }
    }
  }, [approvals, pending]);
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(''), 6000); return () => clearTimeout(t); }, [toast]);
  async function act(fn: () => Promise<unknown>) { try { await fn(); setError(''); } catch (e) { setError(e instanceof Error ? e.message : 'Action failed'); } }
  return <>
    {controlsHost && createPortal(<button className="remote-badge" aria-label="Devices & approvals" title="Devices & approvals" onClick={() => { if (approvals.length + pending.length) setRequestsOpen(true); else setOpen(!open); setUnread(0); }} aria-expanded={open}><Smartphone size={14}/><span>Devices</span> {approvals.length + pending.length + unread > 0 && <b aria-label="Unread notifications">{approvals.length + pending.length + unread}</b>}</button>,controlsHost)}
    <ApprovalPopup open={requestsOpen} approvals={approvals} pending={pending} local={identity.local}
      onClose={() => setRequestsOpen(false)} onResolved={id => {
        setApprovals(items => items.filter(item => item.id !== id));
        setPending(items => items.filter(item => item.id !== id));
      }} />
    {toast && <div className="remote-toast" role="status">{toast}</div>}
    {open && <dialog ref={modal} className="remote-backdrop" aria-label="Devices and approvals" onCancel={() => setOpen(false)} onClick={() => setOpen(false)}><section ref={sheet} className="remote-sheet" onClick={e => e.stopPropagation()}>
      <button className="remote-close" autoFocus onClick={() => setOpen(false)}>Close</button><h2>Devices & approvals</h2>
      {error && <p role="alert">{error}</p>}
      <label><input type="checkbox" checked={mute} onChange={e => { const value = e.target.checked; setMute(value); localStorage.setItem('cse.mute', value ? '1' : '0'); if (!identity.local) void act(() => remotePost('/api/remote/device', { mute: value })); }} /> Mute notifications on this device</label>
      <button onClick={() => { if ('Notification' in window) void Notification.requestPermission(); }}>Enable browser notifications</button>
      {identity.local && <><h3>Device connections</h3><button onClick={() => { setOpen(false); window.dispatchEvent(new Event('copythat-connect-phone')); }}>Connect phone</button><h3>Paired devices</h3>{devices.filter(d => !d.revoked).map(d => <article key={d.id}><label>Device name<input aria-label={`Device name ${d.name}`} defaultValue={d.name} maxLength={80} onBlur={e => { if (e.target.value !== d.name) void act(() => remotePost('/api/remote/device', { id: d.id, name: e.target.value })); }} /></label><p>Paired {new Date(d.paired_at * 1000).toLocaleString()}<br/>Last seen {new Date(d.last_seen * 1000).toLocaleString()} · {d.ip}</p><button onClick={() => void act(() => remotePost('/api/remote/revoke', { id: d.id }))}>Revoke</button></article>)}
      <button onClick={() => void act(() => remotePost('/api/remote/tunnel', {}))}>Start tunnel</button>
      <button onClick={() => void act(async () => setAudit((await get<{ audit: typeof audit }>('/api/remote/audit')).audit))}>Show audit</button>{audit.map((a, i) => <p key={i}>{new Date(a.at * 1000).toLocaleString()} · {a.action} · {a.decision}</p>)}</>}
    </section></dialog>}
  </>;
}
