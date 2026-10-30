import { useEffect, useState } from 'react';
import { Check, ChevronDown, ChevronRight, CircleAlert, LoaderCircle } from 'lucide-react';
import type { ActivityStep, AskResponse } from '@/lib/api';
import { displayText } from '@/lib/display';

// Older conversations already contain an execution trace. Show recorded facts,
// without inventing operation durations that those traces did not measure.
export function recordedActivity(data: AskResponse): ActivityStep[] {
  if (data.activity?.length) {
    const failed = data.trace.some(event => event.type === 'llm_error' || event.type === 'context_limit');
    if (failed && !data.activity.some(step => step.status === 'error')) {
      return data.activity.map((step, index) => index === data.activity!.length - 1
        ? { ...step, status: 'error', detail: data.result.answer } : step);
    }
    return data.activity;
  }
  return data.trace.flatMap(event => {
    let name = '', detail = '';
    if (event.type === 'rank') {
      name = 'Ranked sources';
      detail = data.ranking.map(row => `${row.source}: ${(row.p_useful * 100).toFixed(0)}% useful${row.skipped ? ' · skipped' : ''}`).join('\n');
    } else if (event.type === 'retrieve') {
      name = `Searched ${String(event.source)}`;
      detail = `${Array.isArray(event.returned) ? event.returned.length : 0} records returned. Retrieval ${String(event.calls ?? '')}.`;
    } else if (event.type === 'scores') {
      name = 'Scored evidence';
      detail = 'Checked relevance, directness, authority and freshness.';
    } else if (event.type === 'answer') {
      name = 'Prepared answer';
      detail = `${data.result.citations.length} citations · ${data.result.action}.`;
    } else if (event.type === 'corpus') {
      name = 'Prepared all records';
      detail = `${String(event.records)} records · approximately ${Number(event.estimated_tokens).toLocaleString()} tokens.`;
    } else if (event.type === 'sql') {
      name = 'Ran read-only SQL';
      detail = `${String(event.query)}\n${Array.isArray(event.rows) ? event.rows.length : 0} rows returned.`;
    } else if (event.type === 'mcp_call') {
      name = `Called ${String(event.server)} · ${String(event.tool)}`;
      detail = `${String(event.rows)} rows returned.`;
    } else if (event.type === 'llm_error' || event.type === 'context_limit') {
      name = event.type === 'context_limit' ? 'Context limit exceeded' : 'Answer unavailable';
      detail = data.result.answer;
    }
    return name ? [{ id: event.id, name, detail, status: event.type === 'llm_error' || event.type === 'context_limit' || event.error ? 'error' as const : 'done' as const,
      started_at: typeof event.ts === 'number' ? event.ts : 0 }] : [];
  });
}

export function ActivityLog({ steps, running = false, label = 'Working', duration }: {
  steps: ActivityStep[];
  running?: boolean;
  label?: string;
  duration?: number;
}) {
  const [open, setOpen] = useState(running);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [running]);
  if (!running && !steps.length) return null;
  const active = [...steps].reverse().find(step => step.status === 'running');
  const last = steps.at(-1);
  const failed = steps.some(step => ['error', 'cancelled', 'interrupted'].includes(step.status));
  const elapsed = duration ?? (running && steps[0]?.started_at ? Math.max(0, now / 1000 - steps[0].started_at) : undefined);
  const summary = running ? active?.name || label : failed ? 'Activity · review steps' : 'Activity complete';
  return (
    <section className="activity-log" aria-label="Answer activity">
      <button type="button" className="activity-heading" aria-label={`${summary}${running ? '' : ` · ${steps.length} steps`}`} aria-expanded={open} onClick={() => setOpen(!open)}>
        {running ? <LoaderCircle size={14} className="activity-spinner" aria-hidden="true" /> : failed ? <CircleAlert size={14} /> : <Check size={14} />}
        <span className="activity-current" role={running ? 'status' : undefined}>{displayText(summary)}</span>
        {elapsed != null && <span className="activity-time">{elapsed.toFixed(1)}s</span>}
        {!running && <span className="activity-count">{steps.length} steps</span>}
        {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
      </button>
      {open && <ol className="activity-steps" aria-label="Execution steps">
        {steps.map(step => {
          const seconds = step.status === 'running' ? Math.max(0, now / 1000 - step.started_at) : step.duration_s;
          const unfinished = ['cancelled', 'interrupted'].includes(step.status);
          return <li key={step.id} className={`activity-step activity-${step.status}`}>
            <details>
              <summary>
                {step.status === 'running' ? <LoaderCircle size={13} className="activity-spinner" /> : step.status === 'done' ? <Check size={13} /> : <CircleAlert size={13} />}
                <span>{displayText(step.name)}{unfinished ? ` · ${step.status}` : step.status === 'error' ? ' · failed' : ''}</span>
                {seconds != null && <time>{seconds.toFixed(1)}s</time>}
                <ChevronRight size={12} className="activity-chevron" />
              </summary>
              <p>{displayText(step.detail || (step.status === 'running' ? 'Operation in progress.' : 'Operation finished.'))}</p>
            </details>
          </li>;
        })}
        {!steps.length && <li className="activity-waiting">Waiting for first operation…</li>}
        {running && last && !active && <li className="activity-waiting">{displayText(label)}…</li>}
      </ol>}
    </section>
  );
}
