import { useEffect, useRef, useState } from 'react';
import { Brain, X } from 'lucide-react';
import { get, remotePost } from '../lib/remote';

interface Memory { id: string; text: string; source: string; pinned: boolean; date: string }
interface Settings { enabled: boolean; answer_reuse: boolean }
interface Data { memories: Memory[]; settings: Settings }

export async function remember(text: string) {
  await remotePost('/api/memory', { text });
  window.dispatchEvent(new CustomEvent('copythat-memory', { detail: { kind: 'saved' } }));
}

export function MemoryPanel({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Data>({ memories: [], settings: { enabled: true, answer_reuse: true } });
  const [query, setQuery] = useState('');
  const [text, setText] = useState('');
  const [editing, setEditing] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    let active = true;
    const load = () => { void get<Data>('/api/memory?q=' + encodeURIComponent(query)).then(d => { if (active) setData(d); }).catch(() => { if (active) setError('Could not load memories.'); }); };
    load();
    window.addEventListener('copythat-memory', load);
    const timer = setInterval(load, 3000);
    return () => { active = false; clearInterval(timer); window.removeEventListener('copythat-memory', load); };
  }, [query]);
  async function change(path: string, body: object, saved = false) {
    setBusy(true); setError('');
    try {
      await remotePost('/api/memory' + path, body);
      const next = await get<Data>('/api/memory?q=' + encodeURIComponent(query));
      setData(next);
      if (saved) window.dispatchEvent(new CustomEvent('copythat-memory', { detail: { kind: 'saved' } }));
      return true;
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save changes.'); return false; }
    finally { setBusy(false); }
  }
  return <dialog ref={dialog} className="sources-dialog memory-panel" aria-labelledby="memory-title" onCancel={onClose} onClose={onClose} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className="memory-heading"><h2 id="memory-title"><Brain size={20} /> Memory</h2><button className="icon-button" aria-label="Close memory" onClick={onClose}><X size={18} /></button></div>
    <p>Facts and preferences you ask CopyThat to remember, shared across conversations and devices.</p>
    <label className="memory-toggle"><input type="checkbox" checked={data.settings.enabled} disabled={busy} onChange={e => { const enabled = e.target.checked; setData(d => ({ ...d, settings: { ...d.settings, enabled } })); void change('/settings', { enabled }); }} />Use memory</label>
    <label className="memory-toggle"><input type="checkbox" checked={data.settings.answer_reuse} disabled={busy} onChange={e => { const answer_reuse = e.target.checked; setData(d => ({ ...d, settings: { ...d.settings, answer_reuse } })); void change('/settings', { answer_reuse }); }} />Reuse checked answers</label>
    <form onSubmit={e => { e.preventDefault(); void change('', { text }, true).then(ok => { if (ok) setText(''); }); }}>
      <label>New memory<textarea aria-label="New memory" value={text} maxLength={20000} onChange={e => setText(e.target.value)} /></label>
      <button className="upload-button" disabled={busy || !text.trim()}>Save memory</button>
    </form>
    <label>Search memories<input type="search" aria-label="Search memories" value={query} onChange={e => setQuery(e.target.value)} /></label>
    {error && <p role="alert">{error}</p>}
    <div className="memory-list">
      {data.memories.length === 0 && <p>No memories found.</p>}
      {data.memories.map(m => <article key={m.id} className="memory-item">
        <small>{m.id} · {new Date(m.date).toLocaleDateString()}{m.pinned ? ' · Pinned' : ''}</small>
        {editing === m.id ? <form onSubmit={e => { e.preventDefault(); void change('', { id: m.id, text: editText }, true).then(ok => { if (ok) setEditing(null); }); }}>
          <textarea aria-label="Edit memory text" value={editText} maxLength={20000} onChange={e => setEditText(e.target.value)} />
          <button disabled={busy || !editText.trim()}>Save changes</button><button type="button" onClick={() => setEditing(null)}>Cancel</button>
        </form> : <p>{m.text}</p>}
        <div className="memory-actions">
          <button disabled={busy} aria-label="Edit memory" onClick={() => { setEditing(m.id); setEditText(m.text); }}>Edit</button>
          <button disabled={busy} aria-label={m.pinned ? 'Unpin memory' : 'Pin memory'} onClick={() => void change('', { id: m.id, pinned: !m.pinned })}>{m.pinned ? 'Unpin' : 'Pin'}</button>
          <button disabled={busy} aria-label="Delete memory" onClick={() => void change('/delete', { id: m.id })}>Delete</button>
        </div>
      </article>)}
    </div>
    <button className="upload-button memory-forget" disabled={busy} onClick={() => { if (window.confirm('Forget all saved facts and cached answers? This cannot be undone.')) void change('/clear', {}); }}>Forget everything</button>
  </dialog>;
}
