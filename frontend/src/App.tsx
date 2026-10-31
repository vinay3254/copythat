import { MemoryPanel, remember } from './components/MemoryPanel';
import { WorkspaceAccount } from '@/components/WorkspaceAccount';
import { SourcePicker } from '@/components/SourcePicker';
import { RemoteGate, isRefusal } from './components/RemoteControl';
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
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { SplashScreen } from "@/components/SplashScreen";
import { LoginGate } from "@/components/LoginGate";
import type { AuthConfig, AuthUser } from "@/lib/api";
import { ArrowDown, ArrowUpRight, BookOpen, Brain, Check, ChevronRight, CircleHelp, FileText, Layers, MessageCircle, PanelLeftClose, PanelLeftOpen, PanelRight, Settings2, Search, ShieldCheck, SquarePen, ThumbsDown, ThumbsUp, X, Paperclip, X as XIcon } from "lucide-react";
import { PromptInput } from "@/components/ui/ai-chat-input";
import { DetailsPanel } from "@/components/DetailsPanel";
import { BrandLogo } from "@/components/BrandLogo";
import { ActivityLog, recordedActivity } from "@/components/ActivityLog";
import { PhoneConnectModal } from "@/components/PhoneConnectModal";
import {
  api,
  OUTCOME,
  type AskResponse,
  type ActivityStep,
  type Meta,
  type Mode,
  type CompareResponse,
} from "@/lib/api";
import { displayText, registerModelNames, formatCost } from "@/lib/display";
import { cn } from "@/lib/utils";

const PipelineVisualizer = lazy(() => import('@/components/PipelineVisualizer').then(module => ({ default: module.PipelineVisualizer })));

type Msg =
  | { id: number; role: "user"; text: string; memoryText?: string }
  | { id: number; role: "bot"; data: AskResponse }
  | { id: number; role: "comparison"; data: CompareResponse }
  | { id: number; role: "pending"; mode: Mode; completed?: Partial<Record<"engine" | "llm_sql" | "long_context", AskResponse>> }
  | { id: number; role: "error"; text: string; steps?: ActivityStep[] };

const EFFORTS = ["Low", "Medium", "Max Effort"];
const BUDGET: Record<string, number> = { Low: 3, Medium: 6, "Max Effort": 10 };
const EXAMPLE_ICONS = [
  Layers,
  FileText,
  Search,
  CircleHelp,
  MessageCircle,
  BookOpen,
  Brain,
];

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
  const canonicalText = text.replace(/\[([A-Za-z0-9_.:-]+(?:,\s*[A-Za-z0-9_.:-]+)+)\]/g,
    (_, group: string) => group.split(',').map(id => `[${id.trim()}]`).join(' '));
  const words = canonicalText.split(/(?<=\s)/);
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
            {id.startsWith('MEM-') && <Brain size={12} aria-label="Memory" />}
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
type Live = { stage: string; tokens: number; cost: number; text: string; steps: ActivityStep[] };
const EMPTY_LIVE: Live = { stage: "Checking the question", tokens: 0, cost: 0, text: "", steps: [] };
function Pending({ mode, live = EMPTY_LIVE }: { mode: "engine" | "llm_sql" | "long_context"; live?: Live }) {
  return (
    <div className="pending-state">
      <div className="min-w-0 w-full">
        <ActivityLog steps={live.steps} running label={live.stage} />
        <p className="live-counter" aria-label={`${MODE_LABELS[mode]} live usage`} data-tokens={live.tokens}>
          <Count value={live.tokens} /> tokens · {formatCost(live.cost)}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">{MODE_LABELS[mode]}</p>
        {live.text && <p className="live-answer whitespace-pre-wrap">{displayText(live.text)}</p>}
      </div>
    </div>
  );
}

export default function App() { return <RemoteGate><Workspace /></RemoteGate>; }
const emptySessionUsage = () => ({ tokens: 0, cost: 0, llm: { tokens: 0, cost: 0 }, copythat: { tokens: 0, cost: 0 } });
function Workspace() {
  const [showSplash, setShowSplash] = useState(true);
  const finishSplash = useCallback(() => setShowSplash(false), []);
  const [draft, setDraft] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(() => !window.matchMedia('(max-width: 760px)').matches);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryNote, setMemoryNote] = useState('');
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const saved = (event: Event) => {
      if ((event as CustomEvent).detail?.kind !== 'saved') return;
      setMemoryNote('Remembered');
      clearTimeout(timer);
      timer = setTimeout(() => setMemoryNote(''), 3500);
    };
    window.addEventListener('copythat-memory', saved);
    return () => { clearTimeout(timer); window.removeEventListener('copythat-memory', saved); };
  }, []);
  function saveMemory(text: string) {
    void remember(text).catch(() => setMemoryNote('Could not save memory.'));
  }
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
  const [uploadCount, setUploadCount] = useState(0);

  async function onUpload(files: FileList | null) {
    if (!files?.length) return;
    setUploadCount(n => n + 1);
    try {
      for (const file of Array.from(files)) {
        setUploadNote(`Reading ${file.name}…`);
        try {
          const out = await api.upload(file);
          setUploads(out.files);
          setUploadNote(`Added ${file.name} (${out.chunks} parts). Ask about it now.`);
          api.meta(dataset).then(setMeta).catch(() => {});
        } catch (e) {
          setUploadNote(`Could not add ${file.name}: ${e instanceof Error ? e.message : String(e)}`);
        }
      }
    } finally { setUploadCount(n => n - 1); }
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
  useEffect(() => {
    if (!authChecked || (authConfig?.auth_required && !currentUser)) return;
    api.uploads().then(setUploads).catch(() => {});
  }, [authChecked, authConfig?.auth_required, currentUser]);
  const [metaError, setMetaError] = useState(false);
  const [serviceDisabled, setServiceDisabled] = useState<boolean | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [live, setLive] = useState<Partial<Record<"engine" | "llm_sql" | "long_context", Live>>>({});
  const [session, setSession] = useState(emptySessionUsage);
  const [busy, setBusy] = useState(false);
  const [sessionId, setSessionId] = useState('');
  // "Answer from" per conversation; '' holds the choice for a chat not created yet.
  const [scopes, setScopes] = useState<Record<string, string[]>>(() => {
    try { return JSON.parse(localStorage.getItem('cse.scopes') || '{}'); } catch { return {}; }
  });
  const scope = scopes[sessionId] ?? null;
  function changeScope(value: string[] | null) {
    setScopes(prev => {
      const next = { ...prev };
      if (value) next[sessionId] = value; else delete next[sessionId];
      try { localStorage.setItem('cse.scopes', JSON.stringify(next)); } catch { /* storage unavailable */ }
      return next;
    });
  }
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
    let reconnectTimer: ReturnType<typeof setInterval> | undefined;
    const apply = (snapshot: RemoteSession) => {
      if (!active) return;
      const next: Msg[] = [];
      const usage = emptySessionUsage();
      const addUsage = (system: string, tokens: number, cost: number) => {
        const target = system === 'engine' ? usage.copythat : usage.llm;
        target.tokens += tokens; target.cost += cost;
        usage.tokens += tokens; usage.cost += cost;
      };
      let currentLive: typeof live = {};
      let running = false;
      for (const [i, message] of snapshot.messages.entries()) {
        if (!message.answer) for (const [system, value] of Object.entries(message.live)) {
          addUsage(system, value.response?.result.usage.total_tokens ?? value.total_tokens ?? 0,
            value.response?.result.usage.total_cost_usd ?? value.total_cost_usd ?? 0);
        }
        next.push({ id: i * 2, role: 'user', memoryText: message.request.question, text: `${message.device === 'laptop' ? 'Laptop' : 'Device ' + message.device.slice(0, 6)} · ${message.request.question}` });
        if (message.answer) {
          const data = message.answer;
          next.push('engine' in data ? { id: i * 2 + 1, role: 'comparison', data } : { id: i * 2 + 1, role: 'bot', data });
          const responses = 'engine' in data ? [data.engine, data.long_context, data.llm_sql].filter((r): r is AskResponse => Boolean(r)) : [data];
          for (const r of responses) addUsage(r.mode, r.result.usage.total_tokens, r.result.usage.total_cost_usd);
          const primary = 'engine' in data ? data.engine : data;
          setSelected(primary); setServiceDisabled(primary.jev_disabled);
        } else if (message.status === 'running' || message.status === 'stopping') {
          running = true;
          next.push({ id: i * 2 + 1, role: 'pending', mode: message.request.mode, completed: Object.fromEntries(Object.entries(message.live).filter(([, v]) => v.response).map(([k, v]) => [k, v.response])) });
          currentLive = Object.fromEntries(Object.entries(message.live).map(([system, v]) => [system, { stage: message.status === 'stopping' ? 'Stopping after the current operation' : v.name || 'Working', text: v.text || '', tokens: v.total_tokens || 0, cost: v.total_cost_usd || 0, steps: v.steps || [] }]));
        } else {
          next.push({ id: i * 2 + 1, role: 'error', text: message.status === 'queued' ? 'Queued — waiting for the current question' : message.status === 'cancelled' ? 'Search stopped' : 'Search interrupted or failed', steps: Object.entries(message.live).flatMap(([system, v]) => (v.steps || []).map(step => ({ ...step, id: `${system}-${step.id}` }))) });
        }
      }
      setMessages(next); setSession(usage); setLive(currentLive); setBusy(running);
    };
    const refresh = () => { void get<RemoteSession>('/api/sessions/' + sessionId).then(apply).catch(() => { if (active) setRemoteNote('Reconnecting to conversation…'); }); };
    refresh();
    const events = new EventSource('/api/sessions/' + sessionId + '/events');
    const change = () => { if (!timer) timer = setTimeout(() => { timer = undefined; refresh(); }, 80); };
    events.addEventListener('snapshot', e => apply(JSON.parse((e as MessageEvent).data)));
    for (const kind of ['queued', 'running', 'stage', 'activity', 'usage', 'answer_delta', 'system_done', 'done', 'cancelled', 'error', 'stopping']) events.addEventListener(kind, change);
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
    events.addEventListener('memory', e => window.dispatchEvent(new CustomEvent('copythat-memory', { detail: JSON.parse((e as MessageEvent).data) })));
    events.addEventListener('notification', notify); events.addEventListener('device', notify);
    events.onopen = () => { setRemoteNote(''); clearInterval(reconnectTimer); reconnectTimer = undefined; };
    events.onerror = () => {
      setRemoteNote('Reconnecting…');
      refresh();
      if (!reconnectTimer) reconnectTimer = setInterval(refresh, 1500);
      void get('/api/remote/whoami').catch(e => { if (isRefusal(e)) location.reload(); });
    };
    return () => { active = false; clearTimeout(timer); clearInterval(reconnectTimer); events.close(); };
  }, [sessionId]);
  const [panelOpen, setPanelOpen] = useState(false);
  const [pipelineOpen, setPipelineOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [connectModalOpen, setConnectModalOpen] = useState(false);
  useEffect(() => {
    const connect = () => setConnectModalOpen(true);
    window.addEventListener('copythat-connect-phone',connect);
    return () => window.removeEventListener('copythat-connect-phone',connect);
  }, []);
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
        setMetaError(false);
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
      setSessionId(created.id); setMessages([]); setLive({}); setSession(emptySessionUsage()); setSelected(null); setPanelOpen(false);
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
        if (scope) setScopes(prev => ({ ...prev, [sid]: scope }));
      }
      const known = scope?.filter(name => meta?.sources.some(src => src.name === name));
      await remotePost('/api/sessions/' + sid + '/ask', { question: q, budget: BUDGET[effort] ?? 6, mode, dataset, ...(known?.length ? { sources: known } : {}) });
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
    const serviceFailure = data.trace.some(event => event.type === 'llm_error');
    const contextLimit = data.trace.some(event => event.type === 'context_limit');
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
            {serviceFailure ? 'Answer service unavailable' : contextLimit ? 'Context limit exceeded' : OUTCOME[result.action].label}
          </span>
        </div>
        {data.document && <p className="text-xs text-muted-foreground break-words">Using {data.document.name}</p>}
        <ActivityLog steps={recordedActivity(data)} duration={result.latency_s} />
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
        <button className="details-button" aria-label="Remember this answer" onClick={() => saveMemory(result.answer)}><Brain size={13} />Remember this</button>
        {data.gold && !serviceFailure && !contextLimit && (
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
      submitDisabled={uploadCount > 0}
      value={draft}
      onChange={setDraft}
    />
  );

  const handleLogout = async () => {
    await api.logout().catch(() => {});
    setCurrentUser(null);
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
        <div className="workspace-frame">
            <aside id="conversation-sidebar" className="conversation-sidebar" aria-label="Chat navigation" hidden={!sidebarOpen}>
              <div className="conversation-sidebar-brand"><BrandLogo decorative/><span>CopyThat</span><button className="sidebar-toggle" aria-label="Close sidebar" title="Close sidebar" onClick={() => setSidebarOpen(false)}><PanelLeftClose size={18}/></button></div>
              {busy ? <button className="new-conversation-button" onClick={() => void remotePost('/api/sessions/' + sessionId + '/stop', {}).catch(() => setRemoteNote('Could not stop search'))}>Stop</button>
                : <button className="new-conversation-button" onClick={newChat} aria-label="New chat"><SquarePen size={15}/>New chat</button>}
              <nav className="sidebar-actions" aria-label="Workspace navigation">
                <h2 className="sidebar-section-label">Workspace</h2>
                <button className="upload-button" onClick={() => setSourcesOpen(true)}><BookOpen size={15}/>MCP Servers</button>
                <button className="upload-button" aria-label="Pipeline visualizer" onClick={() => setPipelineOpen(true)}><Layers size={15}/><span>Pipeline</span></button>
                <button className="upload-button" onClick={() => setMemoryOpen(true)}><Brain size={15}/>Memory</button>
                <div id="workspace-device-controls" className="workspace-device-controls"/>
              </nav>
              <details className="sidebar-settings" open={!window.matchMedia('(max-width: 760px)').matches}><summary><Settings2 size={15}/>Answer settings</summary>
            <section className="workspace-options" aria-label="Question settings">
              <ModeSwitch mode={mode} onChange={changeMode}/>
              <label className="dataset-picker"><span>Dataset</span><select aria-label="Dataset" value={dataset} disabled={busy} onChange={e => {
                newChat(); setDataset(e.target.value);
                try { localStorage.setItem('cse.dataset',e.target.value); } catch { /* storage unavailable */ }
              }}>{(meta?.datasets || [{id:'company',label:'Company'}, {id:'kafka',label:'Apache Kafka (real)'}]).map(d => <option key={d.id} value={d.id}>{d.label}</option>)}</select></label>
              <span className="workspace-record-count">{meta?.record_count?.toLocaleString() || '—'} records</span>
              <SourcePicker sources={meta?.sources ?? []} value={scope} onChange={changeScope} disabled={busy} />
            </section>
              </details>
              <nav className="conversation-list" aria-label="Conversations">
                <h2 className="conversation-sidebar-heading">Your chats</h2>
                {sessionList.map(chat => <button key={chat.id} data-session-id={chat.id} className={cn('conversation-list-item', chat.id === sessionId && 'active')} aria-current={chat.id === sessionId ? 'page' : undefined} title={chat.title} onClick={() => { setSessionId(chat.id); if (window.matchMedia('(max-width: 760px)').matches) setSidebarOpen(false); }}><MessageCircle size={14}/><span>{chat.title}</span></button>)}
                {sessionList.length === 0 && <p className="conversation-list-empty">Your conversations appear here.</p>}
              </nav>
              {(presence || remoteNote) && <span role="status">{presence ? 'Phone connected' : ''} {remoteNote}</span>}
              <footer className="sidebar-footer">
                <div className="sidebar-usage"><span className="session-usage" aria-label="Session usage" data-tokens={session.tokens} title="Conversation total">{session.tokens.toLocaleString('en-US')} tokens · {formatCost(session.cost)}</span><span className={cn('service-status', limited && 'limited')} role="status"><span/>{status}</span></div>
                <div className="sidebar-account"><WorkspaceAccount user={currentUser} dark={dark} onToggleTheme={toggleTheme} onLogout={handleLogout}/><span>{currentUser?.name || 'Your workspace'}</span></div>
              </footer>
            </aside>
            {sidebarOpen && <button className="sidebar-backdrop" aria-label="Dismiss sidebar" onClick={() => setSidebarOpen(false)}/>}

          <div className="chat-workspace">
            <header className="app-header">
              <div className="header-brand"><button
                className="sidebar-toggle"
                hidden={sidebarOpen}
                aria-label={sidebarOpen ? 'Close sidebar' : 'Open sidebar'}
                title={sidebarOpen ? 'Close sidebar' : 'Open sidebar'}
                aria-expanded={sidebarOpen}
                aria-controls="conversation-sidebar"
                onClick={() => setSidebarOpen(open => !open)}
              >{sidebarOpen ? <PanelLeftClose size={18}/> : <PanelLeftOpen size={18}/>}</button><span className="workspace-conversation-title">{sessionList.find(chat => chat.id === sessionId)?.title || 'New conversation'}</span></div><div className="topbar-usage" role="group" aria-label="Conversation token and cost totals">
                {([['LLM', session.llm], ['CopyThat', session.copythat]] as const).map(([name, usage]) => <div key={name} className="topbar-usage-item" aria-label={`${name} conversation usage`} data-tokens={usage.tokens} data-cost={usage.cost} title={`${name}: cumulative usage for this conversation, including current generation`}>
                  <span className="topbar-usage-name">{name}</span>
                  <span className="topbar-usage-tokens"><Count value={usage.tokens}/> tokens</span>
                  <span className="topbar-usage-cost">{formatCost(usage.cost)}</span>
                </div>)}
              </div>

            </header>
            {(uploads.length > 0 || uploadNote) && (
              <div className="upload-strip" aria-live="polite">
                {uploads.map((u) => (
                  <span key={u.name} className="upload-chip">
                    <Paperclip size={11} /><span className="upload-file-name">{u.name}</span>
                    <button aria-label={`Remove ${u.name}`} onClick={() => removeUpload(u.name)}><XIcon size={11} /></button>
                  </span>
                ))}
                {uploadNote && <span className="upload-note" role="status">{uploadNote}</span>}
              </div>
            )}
            {empty ? (
              <main id="main-content" className="welcome-view">
                <div className="welcome-content">
                  <div className="eyebrow">
                    <span /> YOUR KNOWLEDGE, CONNECTED
                  </div>
                  <BrandLogo className="welcome-brand-logo" />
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
                <footer className="welcome-footer"><span className="footer-label">Answers grounded in your selected context</span></footer>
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
                    {messages.map((message) => {
                      if (message.role === "user")
                        return (
                          <div key={message.id} className="user-message">
                            <div>{displayText(message.text)}</div>
                            <button className="details-button" aria-label="Remember this message" onClick={() => saveMemory(message.memoryText ?? message.text)}><Brain size={13} />Remember this</button>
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
                            <div className="min-w-0 flex-1"><p>{message.text}</p><ActivityLog steps={message.steps || []} /></div>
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
        {pipelineOpen && <Suspense fallback={null}><PipelineVisualizer data={selected}
          live={busy ? { steps: (live.engine || live.long_context || live.llm_sql)?.steps || [], question: messages.filter(m => m.role === 'user').at(-1)?.text || '', mode: live.engine ? 'engine' : 'long_context' } : undefined}
          onClose={() => setPipelineOpen(false)} /></Suspense>}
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
                MCP Servers
              </h2>
            </div>
            <button
              className="icon-button"
              aria-label="Close MCP servers"
              onClick={() => setSourcesOpen(false)}
            >
              <X size={18} />
            </button>
          </div>
          <p className="mt-3 mb-6 text-sm text-muted-foreground">
            Connect accounts, browse projects, and choose the context to use.
          </p>
          <McpSourcesPanel onChange={() => { api.meta(dataset).then(setMeta).catch(() => {}); }} />

        </dialog>
        {memoryNote && <div className="memory-toast" role="status">{memoryNote}</div>}
        {memoryOpen && <MemoryPanel onClose={() => setMemoryOpen(false)} />}
        <PhoneConnectModal
          isOpen={connectModalOpen}
          onClose={() => setConnectModalOpen(false)}
        />
      </div>
    </MotionConfig>
  );
}
