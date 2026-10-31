import { AccountResources } from '@/components/AccountResources';
import { SourceScopePicker, type SourceSelection } from '@/components/SourceScopePicker';
import { remotePost } from '@/lib/remote';
import { useCallback, useEffect, useState } from 'react';
import { RepositoryPicker, type RepositoryState } from '@/components/RepositoryPicker';

export type McpSource = {
  name: string; description: string; transport: 'stdio' | 'http'; enabled: boolean;
  command?: string; args?: string[]; env?: Record<string, string>; url?: string;
  headers?: Record<string, string>; search_tool?: string; query_arg?: string | null;
  query_prefix?: string;
  extra_args?: Record<string, unknown>; field_map?: Record<string, string>;
  confirmed_absolute_command?: boolean; status?: string; tool_used?: string;
  last_error?: string; variables?: Record<string, boolean>; note?: string;
  repository?: RepositoryState;
  selection?: SourceSelection;
};
type SourceReply = { sources: McpSource[]; presets: McpSource[]; ok: boolean; preview: { text: string }[]; tool_used: string };
async function request(path: string, body?: unknown): Promise<SourceReply> {
  if (body !== undefined) return remotePost<SourceReply>('/api/mcp/' + path, body);
  const response = await fetch('/api/mcp/' + path);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Source request failed');
  return data;
}
const blank: McpSource = { name: '', description: '', transport: 'stdio', command: 'npx', args: [], env: {}, enabled: false };
const variable = (value: string) => /\$\{([A-Za-z_][A-Za-z0-9_]*)\}/.exec(value)?.[1] || '';

export function McpSourcesPanel({ onChange }: { onChange: () => void }) {
  const [selectedTargets, setSelectedTargets] = useState<Record<string,string>>({});
  const [selectedLabels, setSelectedLabels] = useState<Record<string,string>>({});
  const [loadedItems, setLoadedItems] = useState<Record<string,{label:string;target:string}[]>>({});
  const [sources, setSources] = useState<McpSource[]>([]);
  const [presets, setPresets] = useState<McpSource[]>([]);
  const [draft, setDraft] = useState<McpSource | null>(null);
  const [advanced, setAdvanced] = useState('{}');
  const [envNames, setEnvNames] = useState('{}');
  const [headerNames, setHeaderNames] = useState('{}');
  const [note, setNote] = useState('');
  const [working, setWorking] = useState(false);
  const [query, setQuery] = useState('context');
  const refresh = useCallback(async () => {
    const [list, choices] = await Promise.all([request('sources'), request('presets')]);
    setSources(list.sources); setPresets(choices.presets);
  }, []);
  const refreshRepo = useCallback(() => { void refresh(); onChange(); }, [refresh, onChange]);
  useEffect(() => { refresh().catch(e => setNote(String(e.message))); }, []);
  const run = async (action: () => Promise<void>) => {
    setWorking(true); setNote('');
    try { await action(); await refresh(); onChange(); }
    catch (e) { setNote(e instanceof Error ? e.message : 'Source request failed'); }
    finally { setWorking(false); }
  };
  const choose = (source: McpSource) => {
    setDraft({ ...source });
    setEnvNames(JSON.stringify(Object.fromEntries(Object.entries(source.env || {}).map(([k, v]) => [k, variable(v)])), null, 2));
    setHeaderNames(JSON.stringify(Object.fromEntries(Object.entries(source.headers || {}).map(([k, v]) => [k, variable(v)])), null, 2));
    setAdvanced(JSON.stringify({ args: source.args || [], search_tool: source.search_tool || undefined,
      query_arg: source.query_arg === null ? null : source.query_arg || undefined, query_prefix: source.query_prefix || undefined, extra_args: source.extra_args || {}, field_map: source.field_map || {} }, null, 2));
  };
  const refs = (raw: string, headers = false) => {
    const names = JSON.parse(raw);
    if (!names || Array.isArray(names) || typeof names !== 'object') throw new Error('Use an object of environment variable names.');
    return Object.fromEntries(Object.entries(names).map(([key, name]) => {
      if (typeof name !== 'string' || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) throw new Error('Enter environment variable names only, never token values.');
      return [key, (headers && key.toLowerCase() === 'authorization' ? 'Bearer ' : '') + '${' + name + '}'];
    }));
  };
  return <section aria-label="MCP servers" className="mcp-connections">
    <div className="flex justify-between items-center"><h3>Connections</h3>
      <button disabled={working} onClick={() => choose(blank)}>Add server</button></div>
    {sources.map(source => <div className="source-card" key={source.name}>
      <div className="min-w-0 flex-1"><div className="mcp-server-heading"><h3>{source.name}</h3><span className="mcp-status">{source.status}</span></div><p>{source.description}</p>
        <details className="mcp-connection-details"><summary>Connection details</summary>
          {source.tool_used && <small>Tool: {source.tool_used}</small>}
          {Object.entries(source.variables || {}).map(([name, set]) => <div key={name}><small>{name}: {set ? 'set' : 'not set'}</small></div>)}
        </details>
        {source.last_error && <p role="status">{source.last_error}</p>}
        {(source.selection || source.name.toLowerCase().startsWith('github') || source.url?.includes('githubcopilot.com')) &&
          <AccountResources source={source.name} kind={source.selection?.provider || 'github'}
            onSelect={(target, label) => { setSelectedTargets(previous => ({...previous,[source.name]:target})); setSelectedLabels(previous => ({...previous,[source.name]:label})); }}
            onLoaded={items => setLoadedItems(previous => ({...previous,[source.name]:items}))} />}
        {(source.name.toLowerCase().startsWith('github') || source.url?.includes('githubcopilot.com')) &&
          <RepositoryPicker selectedTarget={selectedTargets[source.name]} source={source.name} initial={source.repository || (source.extra_args?.owner && source.extra_args?.repo ? { owner: String(source.extra_args.owner), repo: String(source.extra_args.repo) } : undefined)} onReady={refreshRepo} />}
        {source.selection && <SourceScopePicker selectedTarget={selectedTargets[source.name]} selectedLabel={selectedLabels[source.name]} known={loadedItems[source.name] || []} source={source.name} selection={source.selection} onConnected={refreshRepo} />}
        <details className="mcp-server-management"><summary>Manage connection</summary><div className="mcp-server-actions">
          <button disabled={working} onClick={() => run(async () => {
            const result = await request('sources/test', { name: source.name, query });
            setNote(JSON.stringify(result, null, 2));
          })}>Test</button>
          <button disabled={working} onClick={() => run(async () => {
            await request('sources', { ...source, enabled: !source.enabled });
          })}>{source.enabled ? 'Disable' : 'Enable'}</button>
          <button disabled={working} onClick={() => choose(source)}>Edit</button>
          <button disabled={working} onClick={() => run(async () => { await request('sources/delete', { name: source.name }); })}>Remove</button>
        </div></details>
      </div>
    </div>)}
    <details className="mcp-diagnostics"><summary>Diagnostic options</summary><label className="block mt-3 text-sm">Sample query for Test<input className="mcp-input" value={query} onChange={e => setQuery(e.target.value)} /></label></details>
    {draft && <form className="mcp-form" onSubmit={e => {
      e.preventDefault(); run(async () => {
        const extra = JSON.parse(advanced);
        const allowed = ['args', 'search_tool', 'query_arg', 'query_prefix', 'extra_args', 'field_map'];
        if (Object.keys(extra).some(k => !allowed.includes(k))) throw new Error('Use the named fields for transport and environment settings.');
        await request('sources', { ...draft, ...extra, env: refs(envNames), headers: refs(headerNames, true) });
        setDraft(null);
      });
    }}>
      <h3>Add or edit MCP source</h3>
      <label>Preset<select className="mcp-input" aria-label="Preset" value={presets.some(p => p.name === draft.name) ? draft.name : ""} onChange={e => choose(presets.find(p => p.name === e.target.value) || blank)}>
        <option value="">Custom MCP server</option>
        {presets.map(p => <option value={p.name} key={p.name}>{p.name} {Object.values(p.variables || {}).some(v => !v) ? '· needs configuration' : ''}</option>)}
      </select></label>
      {draft.note && <p className="text-sm">{draft.note}</p>}
      <label>Name<input className="mcp-input" required value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
      <label>Description used for ranking<input className="mcp-input" required value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })} /></label>
      <label>Transport<select className="mcp-input" value={draft.transport} onChange={e => setDraft({ ...draft, transport: e.target.value as 'stdio' | 'http' })}><option>stdio</option><option>http</option></select></label>
      {draft.transport === 'stdio' ? <><label>Command<input className="mcp-input" value={draft.command || ''} onChange={e => setDraft({ ...draft, command: e.target.value })} /></label>
        {draft.command?.startsWith('/') && <label><input type="checkbox" checked={!!draft.confirmed_absolute_command} onChange={e => setDraft({ ...draft, confirmed_absolute_command: e.target.checked })} /> I confirm this executable path</label>}</> : <label>Server URL<input className="mcp-input" value={draft.url || ''} onChange={e => setDraft({ ...draft, url: e.target.value })} /></label>}
      {Object.keys(draft.env || {}).map(key => <label key={key}>{key} environment variable
        <input className="mcp-input" pattern="[A-Za-z_][A-Za-z0-9_]*" value={(() => { try { return JSON.parse(envNames)[key] || ''; } catch { return ''; } })()}
          onChange={e => { let names: Record<string, string> = {}; try { names = JSON.parse(envNames); } catch { /* replace invalid map */ } setEnvNames(JSON.stringify({ ...names, [key]: e.target.value }, null, 2)); }} />
      </label>)}
      <label>Environment: server variable → process variable name<textarea className="mcp-input" rows={4} value={envNames} onChange={e => setEnvNames(e.target.value)} /></label>
      <label>HTTP headers: header name → process variable name<textarea className="mcp-input" rows={3} value={headerNames} onChange={e => setHeaderNames(e.target.value)} /></label>
      <p className="text-sm">Enter variable names only. Set their values in your environment or .env; save to check whether they are set. Authorization uses Bearer authentication.</p>
      {Object.entries(draft.variables || {}).map(([name, set]) => <small className="block" key={name}>{name}: {set ? 'set' : 'not set'}</small>)}
      <label>Arguments and search mapping (JSON)<textarea className="mcp-input" rows={8} value={advanced} onChange={e => setAdvanced(e.target.value)} /></label>
      <label><input type="checkbox" checked={draft.enabled} onChange={e => setDraft({ ...draft, enabled: e.target.checked })} /> Enabled</label>
      <div className="flex gap-4"><button type="submit" disabled={working}>Save source</button><button type="button" onClick={() => setDraft(null)}>Cancel</button></div>
    </form>}
    {note && <pre className="mcp-preview" role="status">{note}</pre>}
  </section>;
}
