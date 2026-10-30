import { useEffect, useRef, useState } from "react";
import { Compass, Moon, PanelRight, SquarePen, Sun, ThumbsDown, ThumbsUp } from "lucide-react";
import { PromptInput } from "@/components/ui/ai-chat-input";
import { DetailsPanel } from "@/components/DetailsPanel";
import { api, OUTCOME, type AskResponse, type Meta } from "@/lib/api";
import { cn } from "@/lib/utils";

type Msg =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "bot"; data: AskResponse }
  | { id: number; role: "pending" }
  | { id: number; role: "error"; text: string };

const MODES = ["Engine", "Engine vs B1", "Engine vs B0", "Adaptive engine"];
const EFFORTS = ["Low", "Medium", "Max Effort"];
const BUDGET: Record<string, number> = { Low: 3, Medium: 6, "Max Effort": 10 };
const STAGES = ["Checking the question", "Ranking sources", "Searching", "Scoring evidence", "Checking for conflicts", "Writing the answer"];

function settingsFor(mode: string, effort: string) {
  return {
    budget: BUDGET[effort] ?? 6,
    compare: mode === "Engine vs B1" ? ["B1"] : mode === "Engine vs B0" ? ["B0"] : [],
    adaptive: mode === "Adaptive engine",
  };
}

function AnswerText({ text, citations, onCite }: { text: string; citations: string[]; onCite: (id: string) => void }) {
  const cites = new Set(citations);
  const parts = text.split(/(\[[A-Za-z0-9_.:-]+\])/g);
  return (
    <p className="whitespace-pre-wrap text-[15px] leading-7">
      {parts.map((part, i) => {
        const id = part.match(/^\[([A-Za-z0-9_.:-]+)\]$/)?.[1];
        return id && cites.has(id) ? (
          <button key={i} onClick={() => onCite(id)}
            className="mx-0.5 inline-flex -translate-y-px items-center rounded-md border bg-muted px-1.5 font-mono text-[11px] leading-5 text-muted-foreground transition-colors hover:border-foreground/30 hover:text-foreground">
            {id}
          </button>
        ) : <span key={i}>{part}</span>;
      })}
    </p>
  );
}

function Pending() {
  const [i, setI] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setI((n) => Math.min(n + 1, STAGES.length - 1)), 900);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground">
      <span className="relative flex size-2">
        <span className="absolute inline-flex size-full animate-ping rounded-full bg-foreground/40" />
        <span className="relative inline-flex size-2 rounded-full bg-foreground/70" />
      </span>
      <span key={i} className="animate-in fade-in duration-300">{STAGES[i]}…</span>
    </div>
  );
}

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [busy, setBusy] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [selected, setSelected] = useState<AskResponse | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [votes, setVotes] = useState<Record<string, boolean>>({});
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem("cse.dark");
      return saved ? saved === "1" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    } catch { return false; }
  });
  const nextId = useRef(1);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => { api.meta().then(setMeta).catch(() => setMeta(null)); }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try { localStorage.setItem("cse.dark", dark ? "1" : "0"); } catch { /* storage blocked */ }
  }, [dark]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages]);

  async function ask(question: string, mode = "Engine", effort = "Medium") {
    const q = question.trim();
    if (!q || busy) return;
    setBusy(true);
    const pendingId = nextId.current + 1;
    setMessages((m) => [...m, { id: nextId.current++, role: "user", text: q }, { id: nextId.current++, role: "pending" }]);
    try {
      const data = await api.ask({ question: q, ...settingsFor(mode, effort) });
      setMessages((m) => m.map((x) => (x.id === pendingId ? { id: x.id, role: "bot", data } : x)));
      setSelected(data);
      setFocus(null);
      if (window.innerWidth >= 1024) setPanelOpen(true);
      setMeta((prev) => (prev ? { ...prev, jev_disabled: data.jev_disabled } : prev));
    } catch (err) {
      const text = err instanceof Error ? err.message : String(err);
      setMessages((m) => m.map((x) => (x.id === pendingId ? { id: x.id, role: "error", text } : x)));
    } finally {
      setBusy(false);
    }
  }

  async function vote(data: AskResponse, helpful: boolean) {
    try {
      const out = await api.feedback(data.result.trace_id, helpful);
      setVotes((v) => ({ ...v, [data.result.trace_id]: helpful }));
      setMeta((prev) => (prev ? { ...prev, priors: out.priors } : prev));
    } catch { /* feedback is best effort */ }
  }

  function inspect(data: AskResponse, cite: string | null = null) {
    setSelected(data);
    setFocus(cite);
    setPanelOpen(true);
  }

  const empty = messages.length === 0;
  const jevDown = meta?.jev_disabled;

  return (
    <div className="flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <Compass className="size-4" />
            </span>
            <span className="text-sm font-semibold tracking-tight">Context Engine</span>
          </div>
          <div className="flex-1" />
          <span className="hidden items-center gap-2 rounded-full border px-2.5 py-1 text-xs text-muted-foreground sm:inline-flex"
            title={jevDown ? "Jev is unavailable; decisions use the rule-based fallback" : `Decisions by ${meta?.jev_model ?? "Jev"}`}>
            <span className={cn("size-1.5 rounded-full", jevDown ? "bg-warn" : "bg-ok")} />
            {jevDown ? "Rule-based fallback" : "Jev online"}
          </span>
          <button onClick={() => { setMessages([]); setSelected(null); setPanelOpen(false); }}
            className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground" aria-label="New chat" title="New chat">
            <SquarePen className="size-4" />
          </button>
          <button onClick={() => setDark((d) => !d)} className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground"
            aria-label="Toggle theme" title="Toggle theme">
            {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
          <button onClick={() => setPanelOpen((o) => !o)} disabled={!selected}
            className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-40"
            aria-label="Toggle decisions panel" title="Decisions">
            <PanelRight className="size-4" />
          </button>
        </header>

        {empty ? (
          <main className="flex flex-1 flex-col items-center justify-center px-4 pb-24">
            <h1 className="text-center text-3xl font-semibold tracking-tight sm:text-4xl">What do you want to know?</h1>
            <p className="mt-3 max-w-md text-center text-sm text-muted-foreground">
              Searches the team’s docs, chats and tickets, checks what to trust, and says so when it doesn’t know.
            </p>
            <div className="mt-8 flex w-full justify-center">
              <PromptInput
                onSubmit={(v, m) => ask(v, m.model, m.effort)}
                placeholder="Ask about the team’s docs, chats, tickets…"
                models={MODES} efforts={EFFORTS} allowAttachments={false}
                collapsedWidth={480} expandedWidth={600}
              />
            </div>
            <div className="mt-6 flex max-w-xl flex-wrap justify-center gap-2">
              {meta?.examples.map((e) => (
                <button key={e.title} onClick={() => ask(e.question)} title={e.question}
                  className="rounded-full border px-3 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground">
                  {e.title}
                </button>
              ))}
            </div>
          </main>
        ) : (
          <>
            <main className="scroll-thin flex-1 overflow-y-auto px-4">
              <div className="mx-auto max-w-2xl space-y-8 py-6">
                {messages.map((m) => {
                  if (m.role === "user") {
                    return (
                      <div key={m.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-2xl bg-muted px-4 py-2.5 text-[15px]">{m.text}</div>
                      </div>
                    );
                  }
                  if (m.role === "pending") return <Pending key={m.id} />;
                  if (m.role === "error") {
                    return <p key={m.id} className="text-sm text-bad">Something went wrong: {m.text}</p>;
                  }
                  const r = m.data.result;
                  const voted = votes[r.trace_id];
                  return (
                    <article key={m.id} className="space-y-3 animate-in fade-in slide-in-from-bottom-1 duration-300">
                      <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium", OUTCOME[r.action].tone)}>
                        <span className="size-1.5 rounded-full bg-current" />
                        {OUTCOME[r.action].label}
                      </span>
                      <AnswerText text={r.answer} citations={r.citations} onCite={(id) => inspect(m.data, id)} />
                      {r.explanation && <p className="text-[13px] text-muted-foreground">{r.explanation}</p>}
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                        <span>{r.calls_used}/{r.budget} retrievals</span>
                        <span>{r.latency_s.toFixed(1)}s</span>
                        <span>${r.cost_usd.toFixed(5)}</span>
                        {m.data.fallbacks > 0 && <span className="text-warn">{m.data.fallbacks} fallback decisions</span>}
                        {m.data.comparisons.map((c) => (
                          <span key={c.system}>{c.system}: {OUTCOME[c.result.action].label.toLowerCase()}, {c.result.calls_used} calls</span>
                        ))}
                        <span className="flex-1" />
                        <button onClick={() => inspect(m.data)} className="rounded-md px-2 py-1 hover:bg-accent hover:text-foreground">Details</button>
                        <button onClick={() => vote(m.data, true)} aria-label="Helpful"
                          className={cn("rounded-md p-1.5 hover:bg-accent hover:text-foreground", voted === true && "text-foreground")}>
                          <ThumbsUp className="size-3.5" />
                        </button>
                        <button onClick={() => vote(m.data, false)} aria-label="Not helpful"
                          className={cn("rounded-md p-1.5 hover:bg-accent hover:text-foreground", voted === false && "text-foreground")}>
                          <ThumbsDown className="size-3.5" />
                        </button>
                      </div>
                    </article>
                  );
                })}
                <div ref={bottom} />
              </div>
            </main>
            <div className="flex shrink-0 justify-center bg-gradient-to-t from-background via-background to-transparent px-4 pb-5 pt-2">
              <PromptInput
                onSubmit={(v, m) => ask(v, m.model, m.effort)}
                placeholder={busy ? "Working on it…" : "Ask a follow-up…"}
                models={MODES} efforts={EFFORTS} allowAttachments={false}
                collapsedWidth={672} expandedWidth={672}
              />
            </div>
          </>
        )}
      </div>

      {panelOpen && (
        <>
          <div className="fixed inset-0 z-30 bg-black/20 lg:hidden" onClick={() => setPanelOpen(false)} />
          <div className="fixed inset-y-0 right-0 z-40 w-full max-w-[420px] animate-in slide-in-from-right-4 duration-200 lg:static lg:z-auto">
            <DetailsPanel data={selected} focus={focus} onClose={() => setPanelOpen(false)} />
          </div>
        </>
      )}
    </div>
  );
}
