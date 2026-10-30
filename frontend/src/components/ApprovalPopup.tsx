import { useEffect, useRef, useState } from 'react';
import { remotePost, type Approval } from '@/lib/remote';

type PairRequest = { id:string; code:string; name:string; expires:number };
export function ApprovalPopup({open,approvals,pending,local,onClose,onResolved}:{
  open:boolean; approvals:Approval[]; pending:PairRequest[]; local:boolean;
  onClose:()=>void; onResolved:(id:string)=>void;
}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const visible=open && approvals.length+pending.length>0;
  useEffect(()=>{
    const node=dialog.current;
    if(visible && node && !node.open) node.showModal();
    if(!visible && node?.open) node.close();
  },[visible]);
  async function decide(id:string,url:string,body:unknown) {
    setBusy(id);setError('');
    try { await remotePost(url,body); onResolved(id); }
    catch(e) {setError(e instanceof Error?e.message:'Could not submit decision');}
    finally {setBusy('');}
  }
  return <dialog ref={dialog} className="approval-popup" aria-label="Approval requests" onCancel={event=>{event.preventDefault();onClose();}}>
    <div className="approval-popup-heading"><h2>Approval needed</h2><button onClick={onClose} aria-label="Review approvals later">Later</button></div>
    <p className="approval-popup-note">Review this request before continuing.</p>
    {error && <p role="alert" className="text-bad">{error}</p>}
    {approvals.map(a=><article key={a.id}>
      <h3>{a.description || a.action.replaceAll('_',' ')}</h3>
      <p>Requested by {a.requester==='laptop'?'Laptop':'paired device'} · Expires {new Date(a.expires*1000).toLocaleTimeString()}</p>
      {a.local_only && !local && <p>Approve this request on the laptop.</p>}
      <div className="approval-popup-actions">
        <button disabled={!!busy || (a.local_only && !local)} onClick={()=>void decide(a.id,'/api/remote/approvals/'+a.id,{choice:'deny'})}>Deny</button>
        <button className="approval-allow" disabled={!!busy || (a.local_only && !local)} onClick={()=>void decide(a.id,'/api/remote/approvals/'+a.id,{choice:'once'})}>{busy===a.id?'Submitting…':'Allow once'}</button>
      </div>
    </article>)}
    {pending.map(p=><article key={p.id}>
      <h3>Pair {p.name}</h3><strong className="pair-code">{p.code}</strong>
      <p>Approve only if this code matches your phone.</p>
      <div className="approval-popup-actions">
        <button disabled={!!busy || !local} onClick={()=>void decide(p.id,'/api/remote/pair/decide',{id:p.id,code:p.code,allow:false})}>Deny</button>
        <button className="approval-allow" disabled={!!busy || !local} onClick={()=>void decide(p.id,'/api/remote/pair/decide',{id:p.id,code:p.code,allow:true})}>Approve device</button>
      </div>
    </article>)}
  </dialog>;
}
