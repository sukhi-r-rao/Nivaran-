// Client for the Nivaran API (python -m nivaran.server). Types mirror nivaran/types.py.

export type TestResult = {
  status: "pass" | "fail" | "error" | "timeout";
  passed: number;
  failed: number;
  errors: number;
  skipped: number;
  duration_s: number;
  first_failure: string;
  output_tail: string;
};

export type Chunk = { chunk_id: string; file: string; qualname: string; kind: string; start_line: number; end_line: number; source: string };
export type ScoredChunk = { chunk: Chunk; score: number; rank: number; sources: string[] };
export type Retrieval = { method: string; query: string; seconds: number; chunks: ScoredChunk[] };
export type LLMResponse = { text: string; prompt_tokens: number; completion_tokens: number; seconds: number; model: string };
export type Attempt = {
  index: number;
  prompt: string;
  response: LLMResponse | null;
  target: string | null;
  diff: string;
  parse_error: string | null;
  test: TestResult | null;
};
export type AgentStep = {
  index: number;
  thought: string;
  tool: string;
  args: Record<string, unknown>;
  observation: string;
  valid: boolean;
  tokens_in: number;
  tokens_out: number;
  seconds: number;
};
export type Verdict = { verdict?: string; reason?: string; [k: string]: unknown };

export type RepairResult = {
  bug_id: string;
  config_name: string;
  status: "pass" | "fail" | "error" | "timeout";
  final_diff: string;
  attempts: Attempt[];
  agent_steps: AgentStep[];
  retrieval: Retrieval | null;
  repro_test: string | null;
  reviewer: Verdict | null;
  fallback: boolean;
  llm_calls: number;
  tokens_in: number;
  tokens_out: number;
  seconds: number;
  error: string | null;
  target: string | null;
  failure: TestResult | null;
  agent_error: string | null;
};

export type JobStatus = "queued" | "running" | "done" | "failed" | "interrupted" | "cancelled";
export type Settings = { bug_id: string; mode: "Pipeline" | "Agent"; model: "Local" | "API"; retriever: string; feedback_rounds: number };

export type Job = {
  id: string;
  title: string;
  settings: Settings;
  status: JobStatus;
  created: number;
  started: number | null;
  finished: number | null;
  error: string | null;
  position: number;
  cancel_requested: boolean;
  outcome: string | null;
  result?: RepairResult | null;
  events?: { event: string; [k: string]: unknown }[];
  live?: LiveEvent[];
};

export type LiveEvent =
  | { event: "reproduced"; failure: TestResult | null }
  | { event: "retrieved"; retrieval: Retrieval }
  | { event: "generating"; attempt: number }
  | { event: "attempt"; attempt: Attempt }
  | { event: "test_writer"; status: string; test?: string; result?: TestResult; raw?: string }
  | { event: "step"; step: AgentStep }
  | { event: "reviewer"; verdict: Verdict }
  | { event: "fallback"; reason: string }
  | { event: "heartbeat"; status: JobStatus; position: number }
  | { event: "end"; job: Job | null };

export type Bug = { bug_id: string; dataset: string; buggy_file: string; buggy_function: string | null; description: string };
export type BugDetail = Bug & { test_cmd: string[]; buggy_src: string };
export type Status = {
  llm_ok: boolean;
  llm_msg: string;
  local_model: string;
  api_model: string;
  api_key: boolean;
  docker: boolean;
  embed_model: string;
};
export type Results = Record<"metrics" | "recall" | "mcnemar" | "failures", Record<string, string>[]>;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export type User = { name: string; email: string };

/** The log-in session: a token from /api/auth/login or /api/auth/signup, kept in this browser. */
const TOKEN_KEY = "nivaran.session";
export const session = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

function headers(extra: Record<string, string> = {}): Record<string, string> {
  const token = session.get();
  return { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...extra };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: headers(init.headers as Record<string, string>) });
  } catch {
    throw new ApiError(0, "The Nivaran server is not reachable. Start it with: python -m nivaran.server");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    // The Vite dev server answers with HTML when the API is down.
    throw new ApiError(res.status, "The Nivaran server is not reachable. Start it with: python -m nivaran.server");
  }
  if (!res.ok) {
    const msg = (body as { error?: string } | null)?.error ?? `Request failed (${res.status})`;
    throw new ApiError(res.status, msg);
  }
  return body as T;
}

export const api = {
  auth: () => request<{ user: User | null; signup_code: boolean }>("/api/auth"),
  signup: (body: { name: string; email: string; password: string; code?: string }) =>
    request<{ token: string; user: User }>("/api/auth/signup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  login: (body: { email: string; password: string }) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  logout: async () => {
    try {
      await request("/api/auth/logout", { method: "POST" });
    } finally {
      session.clear();
    }
  },
  status: () => request<Status>("/api/status"),
  bugs: () => request<Bug[]>("/api/bugs"),
  bug: (id: string) => request<BugDetail>(`/api/bugs/${id}`),
  repairs: () => request<Job[]>("/api/repairs"),
  repair: (id: string) => request<Job>(`/api/repairs/${id}`),
  results: () => request<Results>("/api/results"),
  start: (body: { bug_id: string; mode: string; model: string; retriever: string; rounds: number }) =>
    request<Job>("/api/repairs", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Content-Type": "application/json" },
    }),
  upload: (file: File, q: { description: string; test_cmd: string; mode: string; model: string; retriever: string; rounds: number }) => {
    const qs = new URLSearchParams({ ...q, rounds: String(q.rounds) });
    return request<Job>(`/api/repairs/upload?${qs}`, {
      method: "POST",
      body: file,
      headers: { "Content-Type": "application/zip" },
    });
  },
  cancel: (id: string) => request<Job>(`/api/repairs/${id}/cancel`, { method: "POST" }),
  remove: (id: string) => request<void>(`/api/repairs/${id}`, { method: "DELETE" }),
};

/** Follow a job's progress (newline-delimited JSON). Returns a function that stops it. */
export function streamRepair(id: string, onEvent: (e: LiveEvent) => void, onError: (e: Error) => void): () => void {
  const ctrl = new AbortController();
  (async () => {
    try {
      const res = await fetch(`/api/repairs/${id}/stream`, { headers: headers(), signal: ctrl.signal });
      if (!res.ok || !res.body) throw new ApiError(res.status, `Stream failed (${res.status})`);
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += value;
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (line) onEvent(JSON.parse(line) as LiveEvent);
        }
      }
    } catch (e) {
      if (!ctrl.signal.aborted) onError(e as Error);
    }
  })();
  return () => ctrl.abort();
}
