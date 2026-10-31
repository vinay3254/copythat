import { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';

type Item={id:string;label:string;target:string;kind:string;status?:string};
export function AccountResources({source,kind,onSelect,onLoaded}:{source:string;kind:'github'|'supabase'|'gdrive';onSelect:(target:string,label:string)=>void;onLoaded?:(items:{label:string;target:string}[])=>void}) {
  const [open,setOpen]=useState(false);
  const [items,setItems]=useState<Item[]>([]);
  const [cursor,setCursor]=useState<string|null>(null);
  const [loaded,setLoaded]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [filter,setFilter]=useState('');
  const generation=useRef(0);
  const report=useRef(onLoaded);
  report.current=onLoaded;
  useEffect(()=>{ if(loaded) report.current?.(items); },[items,loaded]);
  const noun=kind==='github'?'repositories':kind==='supabase'?'projects':'files';
  async function load(next?:string) {
    const run=++generation.current;
    setBusy(true);setError('');
    try {
      const response=await fetch('/api/mcp/sources/resources?'+new URLSearchParams({name:source,...(next?{cursor:next}:{})}));
      const data=await response.json();
      if(!response.ok) throw new Error(data.error || 'Could not list account resources');
      if(run!==generation.current) return;
      setItems(previous=>next?[...previous,...data.items.filter((item:Item)=>!previous.some(old=>old.id===item.id))]:data.items);
      setCursor(data.next_cursor || null);setLoaded(true);
    } catch(e) {if(run===generation.current) setError(e instanceof Error?e.message:'Account listing failed');}
    finally {if(run===generation.current) setBusy(false);}
  }
  const shown=items.filter(item=>item.label.toLowerCase().includes(filter.toLowerCase()));
  return <div className="account-resources">
    <button type="button" className="account-resources-toggle" aria-label={`Browse account ${noun} for ${source}`} aria-expanded={open}
      onClick={()=>{setOpen(!open);if(!open && !loaded) void load();}}>
      {open?<ChevronDown size={15}/>:<ChevronRight size={15}/>} Account {noun}{loaded?` (${items.length}${cursor?'+':''})`:''}
    </button>
    {open && <section aria-label={`Account ${noun} for ${source}`}>
      <div className="flex gap-2 items-center mt-2">
        <input className="mcp-input" aria-label={`Filter loaded ${noun} for ${source}`} placeholder={`Filter loaded ${noun}`} value={filter} onChange={e=>setFilter(e.target.value)}/>
        <button type="button" aria-label={`Refresh ${noun} for ${source}`} disabled={busy} onClick={()=>void load()}><RefreshCw size={15}/></button>
      </div>
      {error && <p role="alert" className="text-xs text-bad">{error}</p>}
      {busy && <p role="status" className="text-xs">Loading account {noun}…</p>}
      <ul className="account-resource-list">{shown.map(item=><li key={item.id}>
        <button type="button" disabled={item.kind==='folder'} aria-label={`Use ${item.label}`} onClick={()=>onSelect(item.target,item.label)}>
          <span>{item.label}</span><small>{item.kind==='folder'?'Folder — choose a file':item.status || item.kind}</small>
        </button>
      </li>)}</ul>
      {loaded && !busy && !shown.length && <p className="text-xs">{filter?'No loaded entries match.':'No accessible '+noun+' found.'}</p>}
      {cursor && <button type="button" disabled={busy} onClick={()=>void load(cursor)}>Load more {noun}</button>}
      <p className="text-xs text-muted-foreground mt-2">Visible to connected credentials. Choose an entry, then connect it below.</p>
    </section>}
  </div>;
}
