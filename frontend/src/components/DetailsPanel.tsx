import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import { OUTCOME, type AskResponse } from "@/lib/api";
import { UsageSplit } from "@/components/AnswerMetrics";
import { displayPayload, displayText } from "@/lib/display";

const TABS = [
  "Overview",
  "Evidence",
  "Rounds",
  "Compare",
  "Queries",
  "Trace",
] as const;
type Tab = (typeof TABS)[number];
const LINE_COLORS = Array.from({ length: 6 }, (_, i) => `var(--chart-${i + 1})`);

const f = (n: number | null | undefined, d = 2) =>
  n == null ? "–" : Number(n).toFixed(d);

function Bar({
  label,
  value,
  tick,
  dim,
  note,
}: {
  label: string;
  value: number | null;
  tick?: number;
  dim?: boolean;
  note?: string;
}) {
  const v = Math.max(0, Math.min(1, value ?? 0));
  return (
    <div className="grid grid-cols-[128px_1fr_36px] items-center gap-3 text-[13px]">
      <span className="text-muted-foreground">
        {displayText(label)}
        {note && (
          <span className="ml-1.5 text-[11px] text-muted-foreground">
            {note}
          </span>
        )}
      </span>
      <span className="relative h-1.5 rounded-full bg-muted">
        <span
          className={cn(
            "absolute inset-y-0 left-0 rounded-full",
            dim ? "bg-muted-foreground/40" : "bg-foreground",
          )}
          style={{ width: `${v * 100}%` }}
        />
        {tick != null && (
          <span
            className="absolute -top-1 -bottom-1 w-px bg-bad"
            style={{ left: `${tick * 100}%` }}
          />
        )}
      </span>
      <span className="text-right font-mono text-xs tabular-nums">
        {f(value)}
      </span>
    </div>
  );
}

function Section({
  title,
  children,
  note,
}: {
  title: string;
  children: React.ReactNode;
  note?: string;
}) {
  return (
    <section className="space-y-3">
      <h3 className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
        {title}
      </h3>
      {children}
      {note && <p className="text-xs text-muted-foreground">{note}</p>}
    </section>
  );
}

function Spark({ history }: { history: AskResponse["history"] }) {
  const steps = [...new Set(history.map((h) => h.step))].sort((a, b) => a - b);
  const ids = [...new Set(history.map((h) => h.id))];
  const W = 380,
    H = 110;
  const x = (s: number) =>
    12 + (steps.indexOf(s) / Math.max(1, steps.length - 1)) * (W - 24);
  const y = (p: number) => 8 + (1 - p) * (H - 16);
  return (
    <div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-28 w-full"
        role="img"
        aria-label="P(supports) per record across scoring steps"
      >
        <line
          x1="12"
          x2={W - 12}
          y1={y(0.5)}
          y2={y(0.5)}
          stroke="var(--border)"
          strokeDasharray="3 4"
        />
        {ids.map((id, i) => {
          const pts = history.filter((h) => h.id === id);
          const c = LINE_COLORS[i % LINE_COLORS.length];
          return (
            <g key={id}>
              <polyline
                fill="none"
                stroke={c}
                strokeWidth="1.5"
                points={pts
                  .map((p) => `${x(p.step)},${y(p.p_support)}`)
                  .join(" ")}
              />
              {pts.map((p) => (
                <circle
                  key={p.step}
                  cx={x(p.step)}
                  cy={y(p.p_support)}
                  r="2.5"
                  fill={c}
                />
              ))}
            </g>
          );
        })}
      </svg>
      <div className="mt-1 flex flex-wrap gap-3 text-xs text-muted-foreground">
        {ids.map((id, i) => (
          <span key={id} className="inline-flex items-center gap-1.5">
            <span
              className="size-2 rounded-full"
              style={{ background: LINE_COLORS[i % LINE_COLORS.length] }}
            />
            {id}
          </span>
        ))}
      </div>
    </div>
  );
}

function statusTone(s: string) {
  if (s === "cited") return "text-ok bg-ok/10";
  if (s.startsWith("lost")) return "text-bad bg-bad/10";
  if (s.startsWith("outdated")) return "text-warn bg-warn/15";
  return "text-muted-foreground bg-muted";
}

export function DetailsPanel({
  data,
  focus,
  onClose,
}: {
  data: AskResponse | null;
  focus: string | null;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>(
    focus ? "Evidence" : data?.mode === "llm_sql" ? "Queries" : "Overview",
  );
  const panelRef = useRef<HTMLElement>(null);
  const [sheet, setSheet] = useState(() => window.innerWidth < 1200);
  useEffect(() => {
    const media = matchMedia("(max-width: 1199px)");
    const update = () => setSheet(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  useEffect(() => {
    if (!sheet) return;
    const previous = document.activeElement as HTMLElement | null;
    panelRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    return () => {
      if (previous?.isConnected) previous.focus();
    };
  }, [sheet]);
  useEffect(() => {
    if (tab === "Evidence" && focus) {
      const card = [
        ...(panelRef.current?.querySelectorAll<HTMLElement>(
          "[data-evidence-id]",
        ) ?? []),
      ].find((el) => el.dataset.evidenceId === focus);
      card?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [tab, focus, data]);

  return (
    <aside
      ref={panelRef}
      role={sheet ? "dialog" : undefined}
      aria-modal={sheet || undefined}
      aria-labelledby="decisions-title"
      className="flex h-full w-full flex-col border-l bg-background"
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          onClose();
        }
        if (sheet && event.key === "Tab") {
          const items = [
            ...(panelRef.current?.querySelectorAll<HTMLElement>(
              'button, summary, [tabindex="0"]',
            ) ?? []),
          ].filter((el) => !el.hasAttribute("disabled"));
          const first = items[0],
            last = items[items.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last?.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
          }
        }
      }}
    >
      {/* Mobile drag handle */}
      <div className="flex md:hidden w-full items-center justify-center pt-2.5 pb-1">
        <div className="w-12 h-1 rounded-full bg-muted-foreground/30" />
      </div>

      <div className="flex items-start gap-3 px-5 pt-4 pb-3">
        <div className="min-w-0 flex-1">
          <p id="decisions-title" className="text-sm font-medium">
            Behind the answer
          </p>
          <p className="truncate text-xs text-muted-foreground">
            {data
              ? displayText(data.result.question)
              : "Ask a question to see how it was answered"}
          </p>
        </div>
        <button
          onClick={onClose}
          className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
          aria-label="Close panel"
        >
          <X className="size-4" />
        </button>
      </div>

      <div className="px-5">
        <div
          role="tablist"
          aria-label="Answer details"
          className="flex gap-1 rounded-lg bg-muted p-1 overflow-x-auto no-scrollbar [&>button]:shrink-0 sm:[&>button]:flex-1"
        >
          {TABS.map((t) => (
            <button
              key={t}
              role="tab"
              id={`tab-${t}`}
              aria-selected={tab === t}
              aria-controls="details-content"
              tabIndex={tab === t ? 0 : -1}
              onKeyDown={(event) => {
                const index = TABS.indexOf(t);
                const next =
                  event.key === "ArrowRight"
                    ? TABS[(index + 1) % TABS.length]
                    : event.key === "ArrowLeft"
                      ? TABS[(index + TABS.length - 1) % TABS.length]
                      : event.key === "Home"
                        ? TABS[0]
                        : event.key === "End"
                          ? TABS[TABS.length - 1]
                          : null;
                if (next) {
                  event.preventDefault();
                  setTab(next);
                  panelRef.current
                    ?.querySelector<HTMLButtonElement>(`#tab-${next}`)
                    ?.focus();
                }
              }}
              onClick={() => setTab(t)}
              className={cn(
                "flex-1 rounded-md px-1.5 py-2 text-xs font-medium transition-colors",
                tab === t
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      <div
        id="details-content"
        role="tabpanel"
        aria-labelledby={`tab-${tab}`}
        tabIndex={0}
        className="scroll-thin flex-1 space-y-7 overflow-y-auto px-5 py-5"
      >
        {!data && (
          <p className="text-sm text-muted-foreground">
            No answer selected yet.
          </p>
        )}

        {data && tab === "Queries" && (
          <Section title="SQL queries">
            {data.sql.length === 0 ? (
              <p>No SQL queries were run.</p>
            ) : (
              data.sql.map((q, i) => (
                <div key={i} className="query-card">
                  <p>
                    Query {i + 1} · {q.rows.length} rows · {f(q.ms, 1)} ms
                  </p>
                  <pre>{displayText(q.query)}</pre>
                  {q.error && (
                    <p className="text-bad">{displayText(q.error)}</p>
                  )}
                  <details>
                    <summary>Query results</summary>
                    <pre>{JSON.stringify(displayPayload(q.rows), null, 2)}</pre>
                  </details>
                </div>
              ))
            )}
          </Section>
        )}

        {data && tab === "Overview" && (
          <>
            {data.result.latency_breakdown && <Section title="Latency">
              <dl className="latency-breakdown">{Object.entries(data.result.latency_breakdown).map(([stage, seconds]) =>
                <div key={stage}><dt>{stage === 'answer' ? 'Answer writing' : stage === 'retrieval' ? 'Retrieval' : 'Decisions'}</dt><dd>{seconds.toFixed(3)}s</dd></div>
              )}</dl>
            </Section>}
            <Section title="Usage">
              <UsageSplit usage={data.result.usage} />
            </Section>
            {data.ambiguity != null && (
              <Section
                title="Is the question clear?"
                note={`Asks for clarification before searching at ${data.thresholds.ambiguity} or above (red mark).`}
              >
                <Bar
                  label="P(too vague)"
                  value={data.ambiguity}
                  tick={data.thresholds.ambiguity}
                />
              </Section>
            )}
            {data.ranking.length > 0 ? (
              <Section
                title="Where to look"
                note={`P(useful) from the question and each source’s description. Below ${data.thresholds.floor} is skipped.`}
              >
                <div className="space-y-2.5">
                  {data.ranking.map((r) => (
                    <Bar
                      key={r.source}
                      label={r.source}
                      value={r.p_useful}
                      tick={data.thresholds.floor}
                      dim={!r.searched}
                      note={
                        r.searched
                          ? "searched"
                          : r.skipped
                            ? "skipped"
                            : "not needed"
                      }
                    />
                  ))}
                </div>
              </Section>
            ) : (
              data.result.calls_used === 0 && (
                <p className="text-sm text-muted-foreground">
                  {data.result.action === "clarify"
                    ? "Stopped before searching: the question needs clarification."
                    : "No sources were searched."}
                </p>
              )
            )}
            {data.history.length > 0 && (
              <Section title="How evidence weights changed">
                <Spark history={data.history} />
              </Section>
            )}
            {data.conflicts.length > 0 && (
              <Section title="Contradictions">
                {data.conflicts.map((c) => (
                  <p key={c.a + c.b} className="text-sm">
                    <span className="font-mono text-xs">{c.a}</span> vs{" "}
                    <span className="font-mono text-xs">{c.b}</span>
                    <span className="ml-2 text-xs text-muted-foreground">
                      score {f(c.contradiction_score)}
                    </span>
                  </p>
                ))}
              </Section>
            )}
          </>
        )}

        {data &&
          tab === "Evidence" &&
          (data.evidence.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No evidence retrieved.
            </p>
          ) : (
            <div className="space-y-3">
              <p className="text-xs text-muted-foreground">
                Credibility = authority × freshness, and settles conflicts.
              </p>
              {data.evidence.map((e) => (
                <div
                  key={e.id}
                  data-evidence-id={e.id}
                  className={cn(
                    "evidence-card space-y-3 rounded-xl border p-4 transition-shadow",
                    focus === e.id && "ring-2 ring-ring/60 bg-accent/30",
                  )}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold">
                      {e.id}
                    </span>
                    <span className="flex-1 text-xs text-muted-foreground">
                      {displayText(e.source)} · {e.date}
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[11px] font-medium",
                        statusTone(e.status),
                      )}
                    >
                      {displayText(e.status)}
                    </span>
                  </div>
                  <p className="text-sm leading-relaxed">
                    {displayText(e.text)}
                  </p>
                  <div className="space-y-2">
                    <Bar label="relevance" value={e.relevance / 3} />
                    <Bar label="directness" value={e.directness / 3} />
                    <Bar label="credibility" value={e.credibility} />
                    <Bar label="P(supports)" value={e.p_support} />
                  </div>
                </div>
              ))}
            </div>
          ))}

        {data &&
          tab === "Rounds" &&
          (data.rounds.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No retrieval rounds.
            </p>
          ) : (
            <ol className="space-y-4">
              {data.rounds.map((r) => (
                <li key={r.round} className="grid grid-cols-[24px_1fr] gap-3">
                  <span className="flex size-6 items-center justify-center rounded-full border text-xs font-medium">
                    {r.round}
                  </span>
                  <div className="text-sm">
                    <p>
                      <span className="font-medium">
                        {displayText(r.source)}
                      </span>{" "}
                      <span className="text-muted-foreground">
                        · new {r.new}
                      </span>
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {r.p_sufficient != null && (
                        <>P(sufficient) {f(r.p_sufficient)} · </>
                      )}
                      {displayText(r.decision)}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          ))}

        {data &&
          tab === "Compare" &&
          (data.comparisons.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Pick “Engine vs B1” or “Engine vs B0” in the input to compare.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                {[
                  { system: "Engine", result: data.result },
                  ...data.comparisons,
                ].map(({ system, result: r }) => (
                  <div key={system} className="space-y-2 rounded-xl border p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium">{system}</span>
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 text-[11px] font-medium",
                          OUTCOME[r.action].tone,
                        )}
                      >
                        {OUTCOME[r.action].label}
                      </span>
                      <span className="ml-auto text-xs text-muted-foreground">
                        {r.calls_used} calls · {f(r.latency_s, 1)}s
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      {displayText(r.answer)}
                    </p>
                    <UsageSplit usage={r.usage} />
                  </div>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">
                B1 is the engine without query-aware source ranking. B0 searches
                everything.
              </p>
            </div>
          ))}

        {data && tab === "Trace" && (
          <div className="space-y-1.5">
            <p className="pb-2 text-xs text-muted-foreground">
              Every decision is an event with an id and a parent.
            </p>
            {data.trace.filter(e => e.type === 'mcp_call').map(e => <p key={e.id} className="text-sm mb-2">MCP · {String(e.server)} · {String(e.tool)} · {String(e.rows)} rows · {String(e.ms)} ms {e.error ? `· ${String(e.error)}` : ''}</p>)}
            <TraceTree events={data.trace} />
          </div>
        )}
      </div>
    </aside>
  );
}

function TraceTree({ events }: { events: AskResponse["trace"] }) {
  const ids = new Set(events.map((event) => event.id));
  const visited = new Set<string>();
  function render(event: AskResponse["trace"][number]): React.ReactNode {
    if (visited.has(event.id)) return null;
    visited.add(event.id);
    const { seq, id, parent, type, ...payload } = event;
    return (
      <div key={id} className="min-w-0 space-y-1.5">
        <details className="rounded-lg border px-3 py-2">
          <summary className="cursor-pointer break-words text-xs">
            <span className="mr-2 font-mono text-muted-foreground">{seq}</span>
            <span className="font-medium">{displayText(type)}</span>
            <span className="ml-2 text-muted-foreground">
              {displayText(id)}
            </span>
          </summary>
          <pre className="mt-2 max-w-full overflow-x-auto font-mono text-[11px] leading-relaxed text-muted-foreground">
            {JSON.stringify(displayPayload(payload), null, 2)}
          </pre>
        </details>
        <div className="ml-3 space-y-1.5 border-l pl-2">
          {events.filter((child) => child.parent === id).map(render)}
        </div>
      </div>
    );
  }
  const roots = events.filter(
    (event) => !event.parent || !ids.has(event.parent),
  );
  return (
    <>
      {roots.map(render)}
      {events.filter((event) => !visited.has(event.id)).map(render)}
    </>
  );
}
