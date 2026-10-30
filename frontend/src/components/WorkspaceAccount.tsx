import {useEffect,useRef,useState} from 'react';
import {LogOut,Moon,Sun} from 'lucide-react';
import type {AuthUser} from '@/lib/api';

export function WorkspaceAccount({user,dark,onToggleTheme,onLogout}:{user:AuthUser|null;dark:boolean;onToggleTheme:()=>void;onLogout:()=>void}) {
  const [open,setOpen]=useState(false);
  const root=useRef<HTMLDivElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  useEffect(()=>{
    if(!open) return;
    const outside=(event:PointerEvent)=>{if(!root.current?.contains(event.target as Node)) setOpen(false);};
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape'){setOpen(false);trigger.current?.focus();}};
    document.addEventListener('pointerdown',outside);document.addEventListener('keydown',escape);
    return ()=>{document.removeEventListener('pointerdown',outside);document.removeEventListener('keydown',escape);};
  },[open]);
  useEffect(()=>{if(open) root.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();},[open]);
  return <div className="workspace-account" ref={root}>
    <button ref={trigger} className="workspace-avatar" aria-label="User account" aria-expanded={open} aria-haspopup="menu" onClick={()=>setOpen(!open)}>
      {user?.avatar_url?<img src={user.avatar_url} alt=""/>:(user?.name || 'CopyThat').slice(0,2).toUpperCase()}
    </button>
    {open && <div role="menu" aria-label="Workspace settings" className="workspace-account-menu" onKeyDown={event=>{
      const items=Array.from(root.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') || []);
      const current=items.indexOf(document.activeElement as HTMLButtonElement);
      if(event.key==='ArrowDown' || event.key==='ArrowUp') {event.preventDefault();items[(current+(event.key==='ArrowDown'?1:items.length-1))%items.length]?.focus();}
    }}>
      <div className="workspace-account-identity"><strong>{user?.name || 'Workspace'}</strong>{user && <span>{user.email}</span>}</div>
      <button role="menuitem" aria-label="Toggle theme" onClick={onToggleTheme}>{dark?<Sun size={16}/>:<Moon size={16}/>} {dark?'Light appearance':'Dark appearance'}</button>
      {user && <button role="menuitem" onClick={()=>{setOpen(false);onLogout();}}><LogOut size={16}/>Sign out</button>}
    </div>}
  </div>;
}
