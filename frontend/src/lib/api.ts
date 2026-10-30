import { remotePost, waitApproval } from './remote';
// Types and calls for the Python server (cse/web.py).

export type Mode = "engine" | "llm_sql" | "long_context" | "compare";
export interface CompareResponse {
  engine: AskResponse;
  llm_sql: AskResponse;
  long_context?: AskResponse;
}

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  avatar_url?: string | null;
  provider: "google" | "github" | "dev";
}

export interface AuthConfig {
  google_enabled: boolean;
  github_enabled: boolean;
  dev_login_allowed: boolean;
  auth_required: boolean;
}

export interface AuthState {
  authenticated: boolean;
  user: AuthUser | null;
}

export type Action =
  "answered" | "answered_with_conflict" | "clarify" | "withheld";

export interface Usage {
  decision: { tokens_in: number; tokens_out: number; cost_usd: number; estimated?: boolean };
  answer: { tokens_in: number; tokens_out: number; cost_usd: number; estimated: boolean };
  total_tokens: number;
  total_cost_usd: number;
}

export interface Result {
  question: string;
  action: Action;
  answer: string;
  citations: string[];
  explanation: string;
  calls_used: number;
  budget: number;
  cost_usd: number;
  usage: Usage;
  latency_breakdown?: Record<string, number>;
  latency_s: number;
  trace_id: string;
  memory_checked?: string | null;
  remembered?: boolean;
}

export interface RankRow {
  source: string;
  p_useful: number;
  searched: boolean;
  skipped: boolean;
}
export interface RoundRow {
  round: number;
  source: string;
  new: string;
  p_sufficient: number | null;
  p_underspecified: number | null;
  decision: string;
}
export interface EvidenceRow {
  id: string;
  source: string;
  date: string;
  relevance: number;
  directness: number;
  authority: number;
  freshness: number;
  credibility: number;
  p_support: number | null;
  status: string;
  text: string;
}
export interface TraceEvent {
  seq: number;
  id: string;
  parent: string | null;
  type: string;
  [k: string]: unknown;
}

export interface AskResponse {
  document?: { name: string; parts: number };
  activity?: ActivityStep[];
  records?: Record<string, { source: string; kind?: string }>;
  mode: "engine" | "llm_sql" | "long_context";
  sql: {
    query: string;
    rows: Record<string, unknown>[];
    error: string | null;
    ms: number;
  }[];
  rows_read: number;
  gold?: {
    expected_action: Action;
    answer: string;
    correct_citations: boolean;
  };
  result: Result;
  ambiguity: number | null;
  thresholds: { ambiguity: number; floor: number };
  ranking: RankRow[];
  rounds: RoundRow[];
  evidence: EvidenceRow[];
  history: { step: number; id: string; p_support: number }[];
  conflicts: { a: string; b: string; contradiction_score: number }[];
  fallbacks: number;
  jev_disabled: boolean;
  trace: TraceEvent[];
  comparisons: { system: string; result: Result }[];
}

export interface ActivityStep {
  id: string;
  name: string;
  detail: string;
  status: 'running' | 'done' | 'error' | 'cancelled' | 'interrupted';
  started_at: number;
  duration_s?: number;
}

export interface Meta {
  dataset?: string;
  record_count?: number;
  datasets?: { id: string; label: string }[];
  sources: { name: string; description: string; record_types?: string[] }[];
  examples: { title: string; question: string }[];
  jev_model: string;
  answer_model: string;
  budget: number;
  jev_disabled: boolean;
  priors: { source: string; mean: number; n: number }[];
}

export interface UploadedFile { name: string; chunks: number; added: string }

async function get<T>(url: string): Promise<T> {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data as T;
}

const post = remotePost;

export interface NetworkInfo {
  lan_ip: string;
  port: number;
  lan_url: string;
  tunnel_url: string | null;
  active_url: string;
  qr_svg: string;
}

export const api = {
  meta: async (dataset?: string): Promise<Meta> => {
    const response = await fetch("/api/meta" + (dataset ? "?dataset=" + encodeURIComponent(dataset) : ""));
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  },
  network: async (): Promise<NetworkInfo> => {
    const response = await fetch("/api/network");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  },
  ask: (body: { question: string; budget: number; mode: Mode; dataset?: string }) =>
    post<AskResponse | CompareResponse>("/api/ask", body),
  uploads: async (): Promise<UploadedFile[]> => (await get<{ files: UploadedFile[] }>("/api/uploads")).files,
  upload: async (file: File): Promise<{ chunks: number; files: UploadedFile[] }> => {
    const url = '/api/upload?name=' + encodeURIComponent(file.name);
    const send = async (approval?: string): Promise<{ chunks: number; files: UploadedFile[] }> => {
      const res = await fetch(url, { method: 'POST', body: file, headers: { 'X-CopyThat-Request': '1', ...(approval ? { 'X-CopyThat-Approval': approval } : {}) } });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      if (data.approval_required) return send(await waitApproval(data.approval_required));
      return data;
    };
    return send();
  },
  deleteUpload: async (name: string): Promise<UploadedFile[]> =>
    (await post<{ files: UploadedFile[] }>("/api/uploads/delete", { name })).files,
  authConfig: () => get<AuthConfig>("/api/auth/config"),
  authUser: () => get<AuthState>("/api/auth/user"),
  logout: () => post<{ ok: boolean }>("/api/auth/logout", {}),
  devLogin: (name?: string, email?: string) =>
    post<AuthState>("/api/auth/dev-login", { name, email }),
  feedback: (trace_id: string, helpful: boolean) =>
    post<{ ok: boolean; priors: Meta["priors"] }>("/api/feedback", {
      trace_id,
      helpful,
    }),
};

export const OUTCOME: Record<Action, { label: string; tone: string }> = {
  answered: { label: "Answered", tone: "text-ok bg-ok/10" },
  answered_with_conflict: {
    label: "Sources disagree",
    tone: "text-info bg-info/10",
  },
  clarify: { label: "Needs clarification", tone: "text-warn bg-warn/15" },
  withheld: { label: "Not enough evidence", tone: "text-bad bg-bad/10" },
};

export interface ProgressEvent {
  system: "engine" | "llm_sql" | "long_context";
  response?: AskResponse;
  name?: string;
  text?: string;
  total_tokens?: number;
  total_cost_usd?: number;
  decision?: Usage["decision"];
  answer?: Usage["answer"];
}

// POST is used because the question belongs in the request body. Decode across
// arbitrary byte/frame boundaries and require a terminal event before success.
export async function askStream(
  body: { question: string; budget: number; mode: Mode; dataset?: string },
  progress: (event: string, data: ProgressEvent) => void,
): Promise<AskResponse | CompareResponse> {
  const response = await fetch('/api/ask/stream', {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CopyThat-Request': '1' },
    body: JSON.stringify(body), signal: AbortSignal.timeout(180_000),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  if (!response.body) throw new Error('Streaming is unavailable');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let boundary: RegExpExecArray | null;
      while ((boundary = /\r?\n\r?\n/.exec(buffer))) {
        const frame = buffer.slice(0, boundary.index);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        const lines = frame.split(/\r?\n/);
        const event = lines.find(line => line.startsWith('event:'))?.slice(6).trim() || 'message';
        const raw = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n');
        if (!raw) continue;
        const data = JSON.parse(raw);
        if (event === 'error') throw new Error(data.error || 'Search failed');
        if (event === 'done') return data;
        progress(event, data);
      }
      if (done) throw new Error('Connection closed before the answer finished');
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
