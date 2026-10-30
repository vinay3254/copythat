import { useEffect, useRef, useState } from 'react';
import { remotePost } from '@/lib/remote';

export type RepositoryState = {
  state?: 'fetching' | 'ready' | 'error'; owner?: string; repo?: string;
  files?: number; skipped?: number; partial?: boolean; commit?: string; current?: string; error?: string;
};

export function RepositoryPicker({ source, initial, onReady, selectedTarget }: {
  source: string; selectedTarget?: string;
  initial?: RepositoryState;
  onReady: () => void;
}) {
  const [repository, setRepository] = useState(initial?.owner && initial.repo ? `${initial.owner}/${initial.repo}` : '');
  const [status, setStatus] = useState<RepositoryState | undefined>(initial);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const ready = useRef(onReady);
  ready.current = onReady;
  useEffect(() => { if (initial?.state && status?.state !== 'fetching') setStatus(initial); }, [initial]);
  useEffect(() => {
    if (status?.state !== 'fetching') return;
    let active = true;
    const timer = setInterval(async () => {
      try {
        const response = await fetch('/api/mcp/sources/repository?name=' + encodeURIComponent(source));
        if (!response.ok) throw new Error('Could not check repository progress');
        const data = await response.json();
        if (!active) return;
        setStatus(data.repository);
        if (data.repository?.state === 'ready' || data.repository?.state === 'error') ready.current();
      } catch (e) { if (active) setError(e instanceof Error ? e.message : 'Could not check import progress'); }
    }, 1000);
    return () => { active = false; clearInterval(timer); };
  }, [source, status?.state]);
  useEffect(() => { if (selectedTarget) setRepository(selectedTarget); }, [selectedTarget]);
  const busy = submitting || status?.state === 'fetching';
  return <form className="mt-3 space-y-2" aria-label={`Repository connection for ${source}`} onSubmit={async event => {
    event.preventDefault(); setSubmitting(true); setError('');
    try {
      const result = await remotePost<{repository: RepositoryState}>('/api/mcp/sources/repository', { name: source, repository: repository.trim() });
      setStatus(result.repository);
    } catch (e) { setError(e instanceof Error ? e.message : 'Repository fetch failed'); }
    finally { setSubmitting(false); }
  }}>
    <label className="block text-sm">GitHub repository
      <input className="mcp-input" aria-label={`Repository for ${source}`} placeholder="https://github.com/owner/repository or owner/repository"
        value={repository} onChange={event => setRepository(event.target.value)} required disabled={busy} />
    </label>
    <button type="submit" className="upload-button" disabled={busy}>{busy ? 'Fetching repository…' : 'Fetch repository'}</button>
    <p className="text-xs text-muted-foreground">Fetch source files through connected MCP, then ask questions across the repository.</p>
    {status?.state === 'fetching' && <p role="status" className="text-xs break-words">Fetching · {status.files || 0} files read · {status.current || 'Connecting'}</p>}
    {status?.state === 'ready' && <p role="status" className="text-xs break-words">
      {status.partial ? 'Partial import' : 'Repository ready'} · {status.files} source files · commit {status.commit?.slice(0, 7)}
      {!!status.skipped && ` · ${status.skipped} entries skipped`}
    </p>}
    {(error || status?.error) && <p role="alert" className="text-xs text-bad break-words">{error || status?.error}</p>}
  </form>;
}
