// The shape of site.json, written by scripts/build_site_data.py from results/.
// null always means "not in results/ yet": the page shows it as pending, never as 0.

export type DatasetId = "quixbugs" | "planted" | "bugsinpy";
export type SetupId = "B0" | "B1" | "B2" | "B3" | "B4" | "B5" | "B5+";

export interface TestSummary {
  status: string | null;
  passed: number;
  failed: number;
}

export type SetupResult =
  | { status: "not-applicable" }
  | { status: "not-run"; n: number; total: number | null }
  | {
      status: "done" | "running";
      n: number;
      total: number | null;
      setup_errors: number;
      plausible: number;
      plausible_rate: number | null;
      correct: number | null;
      correct_rate: number | null;
      unreviewed: number;
      recall1: number | null;
      recall5: number | null;
      seconds_median: number;
    };

export interface McNemarRow {
  a: SetupId;
  b: SetupId;
  outcome: "plausible" | "correct";
  n: number;
  a_only: number;
  b_only: number;
  p: number;
}

export interface Suspect {
  name: string | null;
  file: string | null;
  lines: [number | null, number | null];
  score: number;
  sources: string[];
  culprit: boolean | null;
}

export type Step =
  | { kind: "reproduce"; summary: TestSummary | null; output: string }
  | { kind: "rank"; method: string; suspects: Suspect[] }
  | { kind: "context"; method: string; files: string[] }
  | { kind: "tool"; tool: string | null; valid: boolean; args: string; thought: string; observation: string }
  | {
      kind: "attempt";
      index: number;
      target: string | null;
      ok: boolean;
      summary: TestSummary | null;
      output: string;
      parse_error: string | null;
      reply: string;
      diff: string;
    }
  | { kind: "review"; verdict: string | null; reason: string }
  | { kind: "verdict"; kept: boolean; diff: string; reason: string | null };

export type StepKind = Step["kind"];

export interface Run {
  id: string;
  slot: "gcd" | "agent" | "planted" | "nopatch" | null;
  bug: string;
  dataset: DatasetId;
  function: string;
  setup: string;
  source: "experiment" | "app" | "trial";
  status: "kept" | "none";
  attempts: number;
  tool_calls: number;
  seconds: number;
  files: string[];
  diffstat: { add: number; del: number };
  model: string | null;
  version: string | null;
  commit: string | null;
  date: string | null;
  steps: Step[];
}

export interface SiteData {
  generated: string;
  repo: { url: string; stars: number | null };
  paper: { url: string | null; title: string | null };
  site: { url: string | null };
  project: {
    name: string | null;
    description: string | null;
    authors: string[];
    version: string | null;
    python_min: string | null;
    license: string | null;
    local_model: string;
    embed_model: string;
    agent_tools: number;
    agent_max_steps: number;
    per_test_timeout_s: number;
  };
  datasets: Record<DatasetId, { label: string; count: number | null }>;
  setups: SetupId[];
  results: Record<DatasetId, Record<SetupId, SetupResult>>;
  mcnemar: Record<DatasetId, McNemarRow[]>;
  reviewed: boolean;
  gcd: { fastest_s: number | null; runs: number };
  runs: Run[];
  pending_runs: { slot: string; reason: string }[];
}
