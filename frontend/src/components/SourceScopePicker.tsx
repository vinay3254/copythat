import { useEffect, useState } from 'react';
import { remotePost } from '@/lib/remote';

export type SourceSelection = { provider: 'gdrive' | 'supabase'; file_id?: string; project_ref?: string; schemas?: string[] };

export function SourceScopePicker({ source, selection, onConnected, selectedTarget, selectedLabel, known = [] }: {
  source: string; selectedTarget?: string; selectedLabel?: string; known?: { label: string; target: string }[];
  selection: SourceSelection; onConnected: () => void;
}) {
  const drive = selection.provider === 'gdrive';
  const [target, setTarget] = useState(drive ? selection.file_id || '' : selection.project_ref || '');
  const [chosen, setChosen] = useState('');
  useEffect(() => { if (selectedTarget) { setTarget(selectedTarget); setChosen(selectedLabel || ''); } }, [selectedTarget, selectedLabel]);
  // A typed name of a listed file or project means that entry; the server only accepts IDs and links.
  const match = known.find(item => item.label.trim().toLowerCase() === target.trim().toLowerCase());
  const label = match?.label || (known.find(item => item.target === target)?.label ?? chosen);
  const [schemas, setSchemas] = useState((selection.schemas || ['public']).join(', '));
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  return <form className="mt-3 space-y-2" aria-label={`Select context for ${source}`} onSubmit={async event => {
    event.preventDefault(); setBusy(true); setMessage(''); setError('');
    try {
      const result = await remotePost<{ ok: boolean; error?: string }>('/api/mcp/sources/selection', {
        name: source, target: (match?.target || target).trim(), ...(drive ? {} : { schemas }),
      });
      if (!result.ok) throw new Error(result.error || 'Connection failed. Check access to the selected source.');
      setMessage(drive ? 'File connected. Ask questions about its contents.' : 'Project connected. Table structure is available.');
      onConnected();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not connect selected source');
      onConnected();
    } finally { setBusy(false); }
  }}>
    <label className="block text-sm">{drive ? 'Google Drive file' : 'Supabase project'}
      <input className="mcp-input" aria-label={`${drive ? 'Drive file' : 'Supabase project'} for ${source}`}
        placeholder={drive ? 'Paste file link or file ID' : 'Project URL or project reference'}
        value={target} onChange={event => { setTarget(event.target.value); setChosen(''); }} disabled={busy} required />
    </label>
    {label && <p className="text-xs" role="status">Selected: <b>{label}</b>. Press {drive ? 'Connect file' : 'Connect project'} to use it.</p>}
    {!drive && <label className="block text-sm">Schemas
      <input className="mcp-input" aria-label={`Schemas for ${source}`} placeholder="public, analytics"
        value={schemas} onChange={event => setSchemas(event.target.value)} disabled={busy} required />
    </label>}
    <button className="upload-button" type="submit" disabled={busy}>{busy ? 'Connecting…' : drive ? 'Connect file' : 'Connect project'}</button>
    <p className="text-xs text-muted-foreground">{drive
      ? 'Reads selected file through connected MCP, up to 250,000 characters. Folder links are not supported.'
      : 'Read-only table structure: tables, columns, keys and relationships. Table rows are not read.'}</p>
    {busy && <p role="status" className="text-xs">Checking access through MCP…</p>}
    {message && <p role="status" className="text-xs">{message}</p>}
    {error && <p role="alert" className="text-xs text-bad break-words">{error}</p>}
  </form>;
}
