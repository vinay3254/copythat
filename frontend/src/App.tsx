import { RemoteGate } from './components/RemoteControl';
import { get, remotePost, type RemoteSession } from './lib/remote';
import { McpSourcesPanel } from './components/McpSourcesPanel';
import {
  AnimatePresence,
  MotionConfig,
  motion,
  useReducedMotion,
} from "motion/react";
import { ModeSwitch, MODE_LABELS, SPRING } from "@/components/ModeSwitch";
import { AnswerMetrics, UsageComparison, Count } from "@/components/AnswerMetrics";
import { useCallback, useEffect, useRef, useState } from "react";
import { SplashScreen } from "@/components/SplashScreen";
import { LoginGate } from "@/components/LoginGate";
import type { AuthConfig, AuthUser } from "@/lib/api";
import { LogOut } from "lucide-react";
import {
  ArrowDown,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  FileText,
  Layers,
  MessageCircle,
  Moon,
  PanelRight,
  Plus,
  Search,
  ShieldCheck,
  Smartphone,
  Sparkles,
  SquarePen,
  Sun,
  ThumbsDown,
  ThumbsUp,
  Ticket,
  X,
  Paperclip,
  X as XIcon,
} from "lucide-react";
import { PromptInput } from "@/components/ui/ai-chat-input";
import { DetailsPanel } from "@/components/DetailsPanel";
import { AssistantOrb } from "@/components/AssistantOrb";
import { PhoneConnectModal } from "@/components/PhoneConnectModal";
import {
  api,
  OUTCOME,
  type AskResponse,
  type Meta,
  type Mode,
  type CompareResponse,
} from "@/lib/api";
import { displayText, registerModelNames, formatCost } from "@/lib/display";
import { cn } from "@/lib/utils";

type Msg =
  | { id: number; role: "user"; text: string }
  | { id: number; role: "bot"; data: AskResponse }
  | { id: number; role: "comparison"; data: CompareResponse }
  | { id: number; role: "pending"; mode: Mode; completed?: Partial<Record<"engine" | "llm_sql" | "long_context", AskResponse>> }
  | { id: number; role: "error"; text: string };

const EFFORTS = ["Low", "Medium", "Max Effort"];
const BUDGET: Record<string, number> = { Low: 3, Medium: 6, "Max Effort": 10 };
const EXAMPLE_ICONS = [
  Layers,
  FileText,
  Search,
  CircleHelp,
  MessageCircle,
  BookOpen,
];
const SOURCE_ICONS = [BookOpen, MessageCircle, Ticket];
const SOURCE_LABELS: Record<string, string> = {
  docs: "Documents",
  conversations: "Conversations",
  tickets: "Tickets",
};

function AnswerText({
  text,
  citations,
  onCite,
  records,
}: {
  text: string;
  citations: string[];
  records?: Record<string, { source: string; kind?: string }>;
  onCite: (id: string) => void;
}) {
  const reduce = useReducedMotion();
  const words = text.split(/(?<=\s)/);
  const [shown, setShown] = useState(reduce ? words.length : 0);
  useEffect(() => {
    if (reduce) {
      setShown(words.length);
      return;
    }
    setShown(0);
    const start = performance.now();
    const timer = setInterval(() => {
      const n = Math.min(
        words.length,
        Math.floor((performance.now() - start) / 15) + 1,
      );
      setShown(n);
      if (n === words.length) clearInterval(timer);
    }, 15);
    return () => clearInterval(timer);
  }, [text, reduce, words.length]);
  const revealed = words.slice(0, shown).join("");
  const cites = new Set(citations);
  return (
    <p className="whitespace-pre-wrap text-[15px] leading-7">
      {revealed.split(/(\[[A-Za-z0-9_.:-]+\])/g).map((part, i) => {
        const id = part.match(/^\[([A-Za-z0-9_.:-]+)\]$/)?.[1];
        return id && cites.has(id) ? (
          <button
            key={i}
            onClick={() => onCite(id)}
            aria-label={`View evidence ${id}`}
            className="citation-chip"
          >
            {records?.[id]?.kind === 'mcp' ? `${records[id].source} · #${id.split('-').slice(-2, -1)[0]}` : id}
            <ArrowUpRight size={10} />
          </button>
        ) : (
          <span key={i}>{displayText(part)}</span>
        );
      })}
    </p>
  );
}
type Live = { stage: string; tokens: number; cost: number; text: string };
const EMPTY_LIVE: Live = { stage: "Checking the question", tokens: 0, cost: 0, text: "" };
function Pending({ mode, live = EMPTY_LIVE }: { mode: "engine" | "llm_sql" | "long_context"; live?: Live }) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const clock = setInterval(() => setElapsed(n => n + .1), 100);
    return () => clearInterval(clock);
  }, []);
  return (
    <div className="pending-state loading-shimmer" role="status">
      <AssistantOrb small />
      <div className="min-w-0">
        <span className="text-sm">{displayText(live.stage)}…</span>
        <p className="live-counter" aria-label={`${MODE_LABELS[mode]} live usage`} data-tokens={live.tokens}>
          <Count value={live.tokens} /> tokens · {formatCost(live.cost)}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">{MODE_LABELS[mode]} · {elapsed.toFixed(1)}s elapsed</p>
        {live.text && <p className="live-answer whitespace-pre-wrap">{displayText(live.text)}</p>}
      </div>
    </div>
  );
}

export default function App() { return <RemoteGate><Workspace /></RemoteGate>; }
function Workspace() {
  const [showSplash, setShowSplash] = useState(true);
  const finishSplash = useCallback(() => setShowSplash(false), []);
  const [draft, setDraft] = useState("");
  const [mode, setMode] = useState<Mode>(() => {
    try {
      const value = localStorage.getItem("cse.mode");
      if (value === "engine" || value === "compare" || value === "long_context")
        return value;
    } catch {
      /* storage unavailable */
    }
    return "engine";
  });
  function changeMode(value: Mode) {
    setMode(value);
    try {
      localStorage.setItem("cse.mode", value);
    } catch {
      /* storage unavailable */
    }
  }
  const [uploads, setUploads] = useState<{ name: string; chunks: number }[]>([]);
  const [uploadNote, setUploadNote] = useState<string | null>(null);
  useEffect(() => { api.uploads().then(setUploads).catch(() => {}); }, []);
  async function onUpload(files: FileList | null) {
    if (!files?.length) return;
    for (const file of Array.from(files)) {
      try {
        const out = await api.upload(file);
        setUploads(out.files);
        setUploadNote(`Added ${file.name} (${out.chunks} parts). Ask about it now.`);
        api.meta(dataset).then(setMeta).catch(() => {});
      } catch (e) {
        setUploadNote(`Could not add ${file.name}: ${e instanceof Error ? e.message : String(e)}`);
      }
    }
  }
  async function removeUpload(name: string) {
    try {
      setUploads(await api.deleteUpload(name));
      api.meta(dataset).then(setMeta).catch(() => {});
    } catch (e) { setUploadNote(e instanceof Error ? e.message : 'Delete failed'); }
  }
  const [dataset, setDataset] = useState(() => {
    try { return localStorage.getItem('cse.dataset') || 'company'; } catch { return 'company'; }
  });
  const [meta, setMeta] = useState<Meta | null>(null);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [metaError, setMetaError] = useState(false);
  const [serviceDisabled, setServiceDisabled] = useState<boolean | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [live, setLive] = useState<Partial<Record<"engine" | "llm_sql" | "long_context", Live>>>({});
  const [session, setSession] = useState({ tokens: 0, cost: 0 });
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState('');
  const [sessionList, setSessionList] = useState<{ id: string; title: string }[]>([]);
  const [presence, setPresence] = useState(false);
  const [remoteNote, setRemoteNote] = useState('');
  const notificationIds = useRef(new Set<string>());
  useEffect(() => {
    let active = true;
    const refresh = async () => {
      const out = await get<{ sessions: typeof sessionList }>('/api/sessions');
      if (!active) return;
      setSessionList(out.sessions);
      if (!sessionId && out.sessions.length) setSessionId(out.sessions[0].id);
    };
    void refresh().catch(() => setRemoteNote('Could not load conversations'));
    const timer = setInterval(() => { void refresh().catch(() => {}); }, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [sessionId]);
  useEffect(() => {
    if (!sessionId) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const apply = (snapshot: RemoteSession) => {
      if (!active) return;
      const next: Msg[] = [];
      let tokens = 0, cost = 0;
      let currentLive: typeof live = {};
      let running = false;
      for (const [i, message] of snapshot.messages.entries()) {
        next.push({ id: i * 2, role: 'user', text: `${message.device === 'laptop' ? 'Laptop' : 'Device ' + message.device.slice(0, 6)} · ${message.request.question}` });
        if (message.answer) {
          const data = message.answer;
          next.push('engine' in data ? { id: i * 2 + 1, role: 'comparison', data } : { id: i * 2 + 1, role: 'bot', data });
          const responses = 'engine' in data ? [data.engine, data.long_context].filter((r): r is AskResponse => Boolean(r)) : [data];
          for (const r of responses) { tokens += r.result.usage.total_tokens; cost += r.result.usage.total_cost_usd; }
          const primary = 'engine' in data ? data.engine : data;
          setSelected(primary); setServiceDisabled(primary.jev_disabled);
        } else if (message.status === 'running' || message.status === 'stopping') {
          running = true;
          next.push({ id: i * 2 + 1, role: 'pending', mode: message.request.mode, completed: Object.fromEntries(Object.entries(message.live).filter(([, v]) => v.response).map(([k, v]) => [k, v.response])) });
          for (const v of Object.values(message.live)) { tokens += v.total_tokens || v.response?.result.usage.total_tokens || 0; cost += v.total_cost_usd || v.response?.result.usage.total_cost_usd || 0; }
          currentLive = Object.fromEntries(Object.entries(message.live).map(([system, v]) => [system, { stage: message.status === 'stopping' ? 'Stopping after the current operation' : v.name || 'Working', text: v.text || '', tokens: v.total_tokens || 0, cost: v.total_cost_usd || 0 }]));
        } else {
          next.push({ id: i * 2 + 1, role: 'error', text: message.status === 'queued' ? 'Queued — waiting for the current question' : message.status === 'cancelled' ? 'Search stopped' : 'Search interrupted or failed' });
        }
      }
      setMessages(next); setSession({ tokens, cost }); setLive(currentLive); setBusy(running);
    };
    const refresh = () => { void get<RemoteSession>('/api/sessions/' + sessionId).then(apply).catch(() => { if (active) setRemoteNote('Reconnecting to conversation…'); }); };
    refresh();
    const events = new EventSource('/api/sessions/' + sessionId + '/events');
    const change = () => { if (!timer) timer = setTimeout(() => { timer = undefined; refresh(); }, 80); };
    events.addEventListener('snapshot', e => apply(JSON.parse((e as MessageEvent).data)));
    for (const kind of ['queued', 'running', 'stage', 'usage', 'answer_delta', 'system_done', 'done', 'cancelled', 'error', 'stopping']) events.addEventListener(kind, change);
    events.addEventListener('presence', e => { const data = JSON.parse((e as MessageEvent).data); setPresence(data.connected.some((d: string) => d !== 'laptop' && d !== 'script')); });
    const notify = (e: Event) => {
      const event = e as MessageEvent;
      const key = sessionId + ':' + event.lastEventId;
      if (notificationIds.current.has(key)) return;
      notificationIds.current.add(key);
      const data = JSON.parse(event.data);
      const text = event.type === 'device' ? (data.kind === 'revoked' ? 'A device was revoked' : 'A phone connected') : data.kind === 'answer' ? 'Your answer is ready' : 'Approval needed';
      window.dispatchEvent(new CustomEvent('copythat-notification', { detail: text }));
    };
    events.addEventListener('notification', notify); events.addEventListener('device', notify);
    events.onopen = () => setRemoteNote('');
    events.onerror = () => { setRemoteNote('Reconnecting…'); void get('/api/remote/whoami').catch(() => location.reload()); };
    return () => { active = false; clearTimeout(timer); events.close(); };
  }, [sessionId]);
  const [panelOpen, setPanelOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [connectModalOpen, setConnectModalOpen] = useState(false);
  const [selected, setSelected] = useState<AskResponse | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const [inspection, setInspection] = useState(0);
  const [votes, setVotes] = useState<Record<string, boolean>>({});
  const [feedbackError, setFeedbackError] = useState<string | null>(null);
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem("cse.theme.v2");
      return saved
        ? saved === "1"
        : false; // cream background by default
    } catch {
      return false;
    }
  });
  const bottom = useRef<HTMLDivElement>(null);
  const sourceDialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    Promise.all([
      api.authConfig().catch(() => null),
      api.authUser().catch(() => null),
    ]).then(([config, auth]) => {
      setAuthConfig(config);
      if (auth?.authenticated && auth.user) {
        setCurrentUser(auth.user);
      }
      setAuthChecked(true);
    });
  }, []);

  useEffect(() => {
    if (authConfig?.auth_required && !currentUser) return;
    api
      .meta(dataset)
      .then((data) => {
        registerModelNames(data.jev_model, data.answer_model);
        setMeta(data);
        setServiceDisabled(data.jev_disabled);
      })
      .catch(() => setMetaError(true));
  }, [dataset, currentUser, authConfig]);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const follow = () => {
      try {
        if (localStorage.getItem("cse.theme.v2") === null) setDark(false);
      } catch {
        setDark(false);
      }
    };
    media.addEventListener("change", follow);
    return () => media.removeEventListener("change", follow);
  }, []);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);
  useEffect(() => {
    if (sourcesOpen) sourceDialog.current?.showModal();
    else sourceDialog.current?.close();
  }, [sourcesOpen]);
  function toggleTheme() {
    setDark((d) => {
      try {
        localStorage.setItem("cse.theme.v2", d ? "0" : "1");
      } catch {
        /* storage unavailable */
      }
      return !d;
    });
  }
  async function newChat() {
    try {
      const created = await remotePost<RemoteSession>('/api/sessions', {});
      setSessionId(created.id); setMessages([]); setLive({}); setSelected(null); setPanelOpen(false);
    } catch { setRemoteNote('Could not create conversation'); }
  }
  async function ask(question: string, effort = 'Medium') {
    const q = question.trim();
    if (!q) return;
    try {
      let sid = sessionId;
      if (!sid) {
        const created = await remotePost<RemoteSession>('/api/sessions', {});
        sid = created.id; setSessionId(sid);
      }
      await remotePost('/api/sessions/' + sid + '/ask', { question: q, budget: BUDGET[effort] ?? 6, mode, dataset });
      setDraft('');
    } catch (e) { setRemoteNote(e instanceof Error ? e.message : 'Could not queue question'); }
  }
  async function vote(data: AskResponse, helpful: boolean) {
    try {
      const out = await api.feedback(data.result.trace_id, helpful);
      setVotes((v) => ({ ...v, [data.result.trace_id]: helpful }));
      setFeedbackError(null);
      setMeta((prev) => (prev ? { ...prev, priors: out.priors } : prev));
    } catch {
      setFeedbackError(data.result.trace_id);
    }
  }
  function inspect(data: AskResponse, cite: string | null = null) {
    setSelected(data);
    setFocus(cite);
    setInspection((n) => n + 1);
    setPanelOpen(true);
  }
  function renderAnswer(data: AskResponse, key: string | number) {
    const result = data.result,
      voted = votes[result.trace_id];
    return (
      <motion.article
        layout
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={SPRING}
        key={key}
        className="answer-message"
      >
        <div className="answer-byline">
          <span className="answer-logo">
            <Layers size={14} />
          </span>
          <span>{MODE_LABELS[data.mode]}</span>
          <span className={cn("outcome-badge", OUTCOME[result.action].tone)}>
            {result.action === "answered" ? (
              <Check size={11} />
            ) : (
              <CircleHelp size={11} />
            )}
            {OUTCOME[result.action].label}
          </span>
        </div>
        <AnswerText
          text={result.answer}
          citations={result.citations}
          records={data.records}
          onCite={(id) => inspect(data, id)}
        />
        {result.explanation && (
          <p className="answer-explanation">
            <ShieldCheck size={14} />
            <span>{displayText(result.explanation)}</span>
          </p>
        )}
        <AnswerMetrics data={data} />
        {data.gold && (
          <p className="gold-marker" role="status">
            {(data.gold.expected_action === result.action ||
              (data.gold.expected_action === "answered" &&
                result.action === "answered_with_conflict")) &&
            data.gold.correct_citations
              ? "Matches expected answer"
              : "Differs from expected"}
            <span>Expected: {displayText(data.gold.answer)}</span>
            <small>{data.gold.expected_action === "answered" ? "Based on outcome and exact gold citations." : "Based on the expected outcome."}</small>
          </p>
        )}
        <div className="answer-actions">
          <button onClick={() => inspect(data)} className="details-button">
            <PanelRight size={13} />
            Explore details
            <ChevronRight size={12} />
          </button>
          <div className="flex items-center gap-1">
            <button
              aria-label="Helpful"
              aria-pressed={voted === true}
              className={cn("icon-button", voted === true && "selected")}
              onClick={() => vote(data, true)}
            >
              <ThumbsUp size={14} />
            </button>
            <button
              aria-label="Not helpful"
              aria-pressed={voted === false}
              className={cn("icon-button", voted === false && "selected")}
              onClick={() => vote(data, false)}
            >
              <ThumbsDown size={14} />
            </button>
          </div>
          {voted !== undefined && (
            <span className="feedback-note" role="status">
              Feedback saved
            </span>
          )}
          {feedbackError === result.trace_id && (
            <span className="feedback-note text-bad" role="status">
              Couldn’t save feedback. Try again.
            </span>
          )}
        </div>
      </motion.article>
    );
  }
  const empty = messages.length === 0;
  const limited = metaError || serviceDisabled;
  const status = limited
    ? "Limited mode"
    : serviceDisabled !== null
      ? "Online"
      : "Connecting";
  const prompt = (
    <PromptInput
      className="engine-prompt"
      onSubmit={(value, options) => ask(value, options.effort)}
      placeholder={
        busy
          ? "Finding the right context…"
          : empty
            ? "Ask your team’s knowledge…"
            : "Ask a follow-up question…"
      }
      models={[MODE_LABELS[mode]]}
      efforts={EFFORTS}
      allowAttachments={false}
      onUploadFiles={onUpload}
      uploadAccept=".pdf,.docx,.txt,.md,.csv,.json,.log,.png,.jpg,.jpeg,.webp"
      collapsedWidth={640}
      expandedWidth={640}
      disabled={false}
      submitDisabled={false}
      value={draft}
      onChange={setDraft}
      onUpload={onUpload}
    />
  );

  const handleLogout = async () => {
    await api.logout().catch(() => {});
    setCurrentUser(null);
    setUserMenuOpen(false);
  };

  if (showSplash) return <SplashScreen dark={dark} onComplete={finishSplash} />;

  if (authChecked && authConfig?.auth_required && !currentUser) {
    return (
      <LoginGate
        dark={dark}
        onToggleTheme={toggleTheme}
        config={authConfig}
        onLoginSuccess={(user) => {
          setCurrentUser(user);
          setUserMenuOpen(false);
        }}
      />
    );
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="app-layout">
        <a href="#main-content" className="skip-link">
          Skip to content
        </a>
        <nav className="nav-rail" aria-label="Workspace navigation">
          <a
            href="#"
            onClick={(e) => {
              e.preventDefault();
              newChat();
            }}
            aria-label="CopyThat home"
            className="brand-mark"
          >
            <Layers size={22} strokeWidth={1.6} />
          </a>
          <div className="rail-actions">
            <button
              className="rail-button active"
              title="Assistant"
              aria-label="Assistant"
              onClick={() => {
                sourceDialog.current?.close();
                setSourcesOpen(false);
              }}
            >
              <Sparkles size={19} />
            </button>
            <button
              className="rail-button"
              title="New chat"
              aria-label="New chat"
              disabled={busy}
              onClick={newChat}
            >
              <SquarePen size={19} />
            </button>
            <button
              className="rail-button"
              title="Knowledge sources"
              aria-label="Knowledge sources"
              onClick={() => setSourcesOpen(true)}
            >
              <BookOpen size={19} />
            </button>
          </div>
          <button
            className="rail-button mt-auto"
            aria-label="Toggle theme"
            title="Toggle theme"
            onClick={toggleTheme}
          >
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <div className="relative">
            <button
              onClick={() => setUserMenuOpen((o) => !o)}
              className="workspace-avatar cursor-pointer hover:ring-2 hover:ring-primary/40 transition-all flex items-center justify-center overflow-hidden"
              title={currentUser ? `${currentUser.name} (${currentUser.provider})` : "Account"}
              aria-label="User account"
            >
              {currentUser?.avatar_url ? (
                <img src={currentUser.avatar_url} alt={currentUser.name} className="w-full h-full object-cover" />
              ) : (
                currentUser ? currentUser.name.slice(0, 2).toUpperCase() : "CE"
              )}
            </button>
            {userMenuOpen && currentUser && (
              <div
                className="absolute left-14 bottom-0 z-50 w-56 rounded-xl border border-border p-3 shadow-xl bg-card space-y-2.5 text-xs animate-in fade-in"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="pb-2 border-b border-border space-y-0.5">
                  <p className="font-semibold text-foreground truncate">{currentUser.name}</p>
                  <p className="text-[11px] text-muted-foreground truncate">{currentUser.email}</p>
                  <span className="inline-block mt-1 text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-muted text-muted-foreground">
                    {currentUser.provider}
                  </span>
                </div>
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-red-600 dark:text-red-400 hover:bg-red-500/10 transition-colors font-medium text-left"
                >
                  <LogOut size={14} />
                  <span>Sign out</span>
                </button>
              </div>
            )}
          </div>
        </nav>
        <div className="workspace-frame">
          <div className="chat-workspace">
            <header className="app-header">
              <div className="header-brand">
                <span className="mobile-brand">
                  <Layers size={19} />
                </span>
                <span>CopyThat</span>
                <ChevronRight size={13} className="breadcrumb-arrow" />
                <span className="header-section">Assistant</span>
              </div>
              <ModeSwitch mode={mode} onChange={changeMode} />
                <select aria-label="Dataset" value={dataset} disabled={busy} onChange={e => {
                  newChat(); setDataset(e.target.value);
                  try { localStorage.setItem('cse.dataset', e.target.value); } catch { /* storage unavailable */ }
                }}>
                  {(meta?.datasets || [{id:'company',label:'Company'}, {id:'kafka',label:'Apache Kafka (real)'}]).map(d => <option key={d.id} value={d.id}>{d.label}</option>)}
                </select>
                <span className="text-xs text-muted-foreground">{meta?.record_count?.toLocaleString()} records</span>
                <button className="upload-button" onClick={() => setSourcesOpen(true)}><BookOpen size={13} />Sources</button>
              <div className="header-actions">
                <span className="session-usage" aria-label="Session usage" data-tokens={session.tokens} title="Conversation total; New chat resets it">
                  {session.tokens.toLocaleString("en-US")} tokens · {formatCost(session.cost)}
                </span>
                <span
                  className={cn("service-status", limited && "limited")}
                  role="status"
                >
                  <span />
                  {status}
                </span>
                <span className="header-divider" />
                <button
                  className="icon-button"
                  onClick={newChat}
                  disabled={busy}
                  aria-label="Start new chat"
                  title="New chat"
                >
                  <Plus size={18} />
                </button>
                <button
                  className="icon-button"
                  onClick={() => setConnectModalOpen(true)}
                  aria-label="Connect phone"
                  title="Connect phone (QR code / mobile link)"
                >
                  <Smartphone size={17} />
                </button>
                <button
                  className="icon-button mobile-theme"
                  onClick={toggleTheme}
                  aria-label="Toggle theme"
                >
                  {dark ? <Sun size={17} /> : <Moon size={17} />}
                </button>
                <button
                  className={cn("icon-button", panelOpen && "selected")}
                  onClick={() => setPanelOpen((o) => !o)}
                  disabled={!selected}
                  aria-label="Toggle details panel"
                  title="Answer details"
                >
                  <PanelRight size={17} />
                </button>
              </div>
            </header>
            <div className="remote-session-bar">
              <label>Conversation <select aria-label="Conversation" value={sessionId} onChange={e => setSessionId(e.target.value)}><option value="" disabled>Choose conversation</option>{sessionList.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}</select></label>
              <span role="status">{presence ? 'Phone connected' : 'Laptop session'} {remoteNote}</span>
              {busy && <button onClick={() => void remotePost('/api/sessions/' + sessionId + '/stop', {}).catch(() => setRemoteNote('Could not stop search'))}>Stop</button>}
            </div>
            {(uploads.length > 0 || uploadNote) && (
              <div className="upload-strip" aria-live="polite">
                {uploads.map((u) => (
                  <span key={u.name} className="upload-chip">
                    <Paperclip size={11} />{u.name}
                    <button aria-label={`Remove ${u.name}`} onClick={() => removeUpload(u.name)}><XIcon size={11} /></button>
                  </span>
                ))}
                {uploadNote && <span className="upload-note">{uploadNote}</span>}
              </div>
            )}
            {empty ? (
              <main id="main-content" className="welcome-view">
                <div className="welcome-content">
                  <div className="eyebrow">
                    <span /> YOUR KNOWLEDGE, CONNECTED
                  </div>
                  <AssistantOrb />
                  <h1>
                    A little context.
                    <br />
                    <span>A clearer answer.</span>
                  </h1>
                  <p className="hero-subtitle">
                    Bring your questions. We’ll connect the dots.
                  </p>
                  <div className="welcome-composer">
                    {prompt}
                    <div className="input-hint">
                      <ShieldCheck size={12} />
                      <span>
                        Grounded in your sources. Clear about uncertainty.
                      </span>
                    </div>
                  </div>
                  <section
                    className="suggestions"
                    aria-label="Example questions"
                  >
                    <div className="suggestion-heading">
                      <span>Start with a little curiosity</span>
                      <ArrowDown size={12} />
                    </div>
                    <div className="suggestion-grid">
                      {meta?.examples.map((example, i) => {
                        const Icon = EXAMPLE_ICONS[i % EXAMPLE_ICONS.length];
                        return (
                          <button
                            key={example.title}
                            className="suggestion-card"
                            title={example.question}
                            onClick={() => ask(example.question)}
                          >
                            <span className="suggestion-icon">
                              <Icon size={15} strokeWidth={1.6} />
                            </span>
                            <span className="suggestion-copy">
                              <span>{displayText(example.title)}</span>
                              <span>{displayText(example.question)}</span>
                            </span>
                            <ArrowUpRight
                              className="suggestion-arrow"
                              size={13}
                            />
                          </button>
                        );
                      })}
                    </div>
                    {metaError && (
                      <p
                        className="text-xs text-muted-foreground mt-4"
                        role="status"
                      >
                        Knowledge sources unavailable. You can retry by
                        refreshing.
                      </p>
                    )}
                  </section>
                </div>
                <footer className="welcome-footer">
                  <span className="footer-label">
                    A single place for your team’s knowledge
                  </span>
                  <button
                    className="source-strip"
                    onClick={() => setSourcesOpen(true)}
                    aria-label="View connected knowledge sources"
                  >
                    {(
                      meta?.sources ?? [
                        { name: "docs", description: "Documents" },
                        {
                          name: "conversations",
                          description: "Team conversations",
                        },
                        { name: "tickets", description: "Issue tracker" },
                      ]
                    ).map((source, i) => {
                      const Icon = SOURCE_ICONS[i % 3];
                      return (
                        <span
                          key={source.name}
                          title={displayText(source.description)}
                        >
                          <Icon size={13} />
                          {SOURCE_LABELS[source.name] ??
                            displayText(source.name)}
                          <span
                            className={cn(
                              "source-dot",
                              !meta && "disconnected",
                            )}
                          />
                        </span>
                      );
                    })}
                  </button>
                </footer>
              </main>
            ) : (
              <>
                <main id="main-content" className="conversation scroll-thin">
                  <div
                    className={cn(
                      "conversation-column",
                      messages.some(
                        (m) =>
                          m.role === "comparison" ||
                          (m.role === "pending" && m.mode === "compare"),
                      ) && "has-compare",
                    )}
                  >
                    <div className="conversation-start">
                      <span />
                      New conversation
                      <span />
                    </div>
                    {messages.map((message) => {
                      if (message.role === "user")
                        return (
                          <div key={message.id} className="user-message">
                            <div>{displayText(message.text)}</div>
                          </div>
                        );
                      if (message.role === "pending")
                        return message.mode === "compare" ? (
                          <motion.div
                            layout
                            className="compare-grid"
                            key={message.id}
                          >
                            {(["long_context", "engine"] as const).map(system =>
                              message.completed?.[system]
                                ? renderAnswer(message.completed[system]!, `${message.id}-${system}`)
                                : <Pending key={system} mode={system} live={live[system]} />)}
                          </motion.div>
                        ) : (
                          message.completed?.[message.mode]
                            ? renderAnswer(message.completed[message.mode]!, message.id)
                            : <Pending key={message.id} mode={message.mode} live={live[message.mode]} />
                        );
                      if (message.role === "error")
                        return (
                          <div
                            key={message.id}
                            className="inline-error"
                            role="status"
                          >
                            <CircleHelp size={16} />
                            <p>{message.text}</p>
                          </div>
                        );
                      if (message.role === "comparison")
                        return (
                          <motion.div
                            layout
                            transition={SPRING}
                            className="compare-grid"
                            key={message.id}
                          >
                            {([message.data.long_context, message.data.engine].filter(Boolean)).map(data =>
                              data && renderAnswer(data, `${message.id}-${data.mode}`))}
                            <UsageComparison data={message.data} />
                          </motion.div>
                        );
                      return renderAnswer(message.data, message.id);
                    })}
                    <div ref={bottom} />
                  </div>
                </main>
                <div className="pinned-composer">
                  {prompt}
                  <p>
                    Answers follow the evidence. Explore details to see the full
                    picture.
                  </p>
                </div>
              </>
            )}
          </div>
          <AnimatePresence>
            {panelOpen && (
              <>
                <div
                  className="panel-backdrop"
                  onClick={() => setPanelOpen(false)}
                />
                <motion.div
                  className="details-container"
                  initial={{ opacity: 0, x: 24 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: 24 }}
                  transition={SPRING}
                >
                  <DetailsPanel
                    key={`${selected?.result.trace_id}-${inspection}`}
                    data={selected}
                    focus={focus}
                    onClose={() => setPanelOpen(false)}
                  />
                </motion.div>
              </>
            )}
          </AnimatePresence>
        </div>
        <dialog
          ref={sourceDialog}
          className="sources-dialog"
          onCancel={() => setSourcesOpen(false)}
          onClose={() => setSourcesOpen(false)}
          onClick={(event) => {
            if (event.target === event.currentTarget) setSourcesOpen(false);
          }}
          aria-labelledby="sources-title"
        >
          <div className="flex items-center justify-between">
            <div>
              <p className="eyebrow mb-2">YOUR WORKSPACE</p>
              <h2
                id="sources-title"
                className="text-xl font-medium tracking-tight"
              >
                Connected knowledge
              </h2>
            </div>
            <button
              className="icon-button"
              aria-label="Close sources"
              onClick={() => setSourcesOpen(false)}
            >
              <X size={18} />
            </button>
          </div>
          <p className="mt-3 mb-6 text-sm text-muted-foreground">
            The right context starts with the right sources.
          </p>
          {meta?.sources.filter(source => !source.record_types?.includes('mcp') && source.name !== 'uploads').map((source, i) => {
            const Icon = SOURCE_ICONS[i % 3];
            return (
              <div className="source-card" key={source.name}>
                <Icon size={18} />
                <div>
                  <h3>
                    {SOURCE_LABELS[source.name] ?? displayText(source.name)}
                  </h3>
                  <p>{displayText(source.description)}</p>
                </div>
                <span className="source-dot" aria-label="Available" />
              </div>
            );
          })}
          {uploads.map(u => <div className="source-card" key={u.name}><Paperclip size={18} /><div><h3>{u.name}</h3><p>{u.chunks} uploaded chunks</p></div><span className="source-dot" /></div>)}
          <McpSourcesPanel onChange={() => { api.meta(dataset).then(setMeta).catch(() => {}); }} />
          {!meta && (
            <p className="text-sm text-muted-foreground">
              Sources are unavailable. Refresh to reconnect.
            </p>
          )}
        </dialog>
        <PhoneConnectModal
          isOpen={connectModalOpen}
          onClose={() => setConnectModalOpen(false)}
        />
      </div>
    </MotionConfig>
  );
}
