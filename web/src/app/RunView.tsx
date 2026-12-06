import { useEffect, useMemo, useState } from "react";
import { api, streamRepair, type AgentStep, type Attempt, type Job, type LiveEvent, type Retrieval, type TestResult, type Verdict } from "../api";
import { linkProps, navigate } from "../router";
import { Diff, Note, PageHead, StatusChip, duration, stripAnsi } from "./ui";

type Model = {
  reproduced: boolean;
  failure: TestResult | null;
  retrieval: Retrieval | null;
  generating: number | null;
  attempts: Attempt[];
  repro: { status: string; test?: string; result?: TestResult } | null;
  steps: AgentStep[];
  verdict: Verdict | null;
  fallback: string | null;
};

function fromEvents(events: LiveEvent[]): Model {
  const m: Model = { reproduced: false, failure: null, retrieval: null, generating: null, attempts: [], repro: null, steps: [], verdict: null, fallback: null };
  for (const e of events) {
    if (e.event === "reproduced") {
      m.reproduced = true;
      m.failure = e.failure;
    } else if (e.event === "retrieved") m.retrieval = e.retrieval;
    else if (e.event === "generating") m.generating = e.attempt;
    else if (e.event === "attempt") {
      m.attempts.push(e.attempt);
      m.generating = null;
    } else if (e.event === "test_writer") m.repro = { status: e.status, test: e.test, result: e.result };
    else if (e.event === "step") m.steps.push(e.step);
    else if (e.event === "reviewer") m.verdict = e.verdict;
    else if (e.event === "fallback") m.fallback = e.reason;
  }
  return m;
}

function fromResult(job: Job): Model {
  const r = job.result;
  return {
    reproduced: !!r?.failure,
    failure: r?.failure ?? null,
    retrieval: r?.retrieval ?? null,
    generating: null,
    attempts: r?.attempts ?? [],
    repro: r?.repro_test ? { status: "done", test: r.repro_test } : null,
    steps: r?.agent_steps ?? [],
    verdict: r?.reviewer ?? null,
    fallback: r?.fallback ? r.agent_error || "the agent did not finish" : null,
  };
}

type StageState = "pending" | "active" | "done" | "retry" | "fail";

export function RunView({ id }: { id: string }) {
  const [job, setJob] = useState<Job | null>(null);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [error, setError] = useState("");
  const [, setTick] = useState(0);

  useEffect(() => {
    let stop = () => {};
    let alive = true;
    setJob(null);
    setEvents([]);
    setError("");
    api.repair(id).then(
      (j) => {
        if (!alive) return;
        setJob(j);
        if (j.status === "queued" || j.status === "running") {
          stop = streamRepair(
            id,
            (e) => {
              if (e.event === "end") {
                if (e.job) setJob(e.job);
              } else if (e.event === "heartbeat") {
                setJob((p) => (p ? { ...p, status: e.status, position: e.position } : p));
              } else setEvents((p) => [...p, e]);
            },
            (err) => setError(err.message),
          );
        } else setEvents(j.live ?? []);
      },
      (e) => alive && setError(e.message),
    );
    return () => {
      alive = false;
      stop();
    };
  }, [id]);

  const activeJob = job && (job.status === "running" || job.status === "queued");
  useEffect(() => {
    if (!activeJob) return;
    const t = setInterval(() => setTick((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, [activeJob]);

  const model = useMemo(() => (events.length || !job?.result ? fromEvents(events) : fromResult(job)), [events, job]);

  if (error && !job) {
    return (
      <div className="page">
        <PageHead kicker="Repair" title="Repair not found" />
        <Note tone="error">{error}</Note>
        <a className="btn btn-dark" {...linkProps("/app/history")}>
          Go to History
        </a>
      </div>
    );
  }
  if (!job) return <div className="page muted">Loading…</div>;

  const agent = job.settings.mode === "Agent";
  const result = job.result ?? null;
  const done = !activeJob;
  const outcome = result?.status;

  const stages = agent ? agentStages(model, done, outcome) : pipelineStages(model, done, outcome);

  const cancel = async () => {
    try {
      setJob(await api.cancel(job.id));
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const remove = async () => {
    if (!confirm("Delete this repair from the history? This cannot be undone.")) return;
    try {
      await api.remove(job.id);
      navigate("/app/history");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="page run">
      <PageHead kicker={`${job.settings.mode} · ${job.settings.model} model${agent ? "" : ` · ${job.settings.retriever} · ${job.settings.feedback_rounds} rounds`}`} title={job.title}>
        <div className="run-actions">
          <StatusChip status={outcome && done ? outcome : job.status} pulse={!!activeJob} />
          <span className="muted small mono">{duration(job.started, job.finished)}</span>
          {activeJob ? (
            <button className="btn btn-ghost btn-sm" onClick={cancel} disabled={job.cancel_requested}>
              {job.cancel_requested ? "Cancelling…" : "Cancel"}
            </button>
          ) : (
            <button className="btn btn-ghost btn-sm" onClick={remove}>
              Delete
            </button>
          )}
        </div>
      </PageHead>

      {job.status === "queued" && <Note tone="neutral">Queued: {job.position} repair(s) ahead. The local model runs one repair at a time.</Note>}
      {job.cancel_requested && activeJob && <Note tone="retry">Cancelling: the repair stops after the current model call or test run.</Note>}
      {job.error && done && <Note tone={job.status === "cancelled" ? "neutral" : "error"}>{job.error}</Note>}
      {error && <Note tone="error">{error}</Note>}

      <ol className="rail" aria-label="Progress">
        {stages.map((s) => (
          <li key={s.name} className={`rail-step ${s.state}`}>
            <span className="rail-bar" />
            <span className="rail-name">{s.name}</span>
            <span className="rail-note">{s.note}</span>
          </li>
        ))}
      </ol>

      {result && done && <FinalCard job={job} />}

      <div className="timeline">
        <Card n="01" title="Reproduce" state={stages[0].state}>
          {model.failure ? <Failure t={model.failure} /> : <Waiting text="Running the tests on the buggy code…" active={!!activeJob} />}
        </Card>

        {agent ? (
          <>
            <Card n="02" title="Test-writer" state={stages[1].state}>
              {model.repro?.test ? (
                <>
                  <p className="muted small">An extra test that reproduces the bug; kept only if it fails on the buggy code.</p>
                  <pre className="code-block">{model.repro.test}</pre>
                  {model.repro.result && <TestLine t={model.repro.result} prefix="On the buggy code:" />}
                </>
              ) : model.repro ? (
                <Waiting text="Writing a reproduction test…" active={!!activeJob} />
              ) : (
                <Waiting text="Waiting…" active={false} />
              )}
            </Card>
            <Card n="03" title={`Debug agent${model.steps.length ? ` · ${model.steps.length} steps` : ""}`} state={stages[2].state}>
              {model.steps.length === 0 && <Waiting text="The agent is thinking…" active={!!activeJob && stages[2].state === "active"} />}
              <ol className="steps">
                {model.steps.map((s) => (
                  <Step key={s.index} s={s} />
                ))}
              </ol>
              {model.fallback && <Note tone="retry">The agent did not finish ({model.fallback}); the fixed pipeline took over.</Note>}
              {model.attempts.length > 0 && (
                <div className="attempts">
                  {model.attempts.map((a) => (
                    <AttemptCard key={a.index} a={a} />
                  ))}
                </div>
              )}
            </Card>
            <Card n="04" title="Reviewer" state={stages[3].state}>
              {model.verdict ? <VerdictView v={model.verdict} /> : <Waiting text="Waiting for a patch to review…" active={false} />}
            </Card>
          </>
        ) : (
          <>
            <Card n="02" title="Retrieve" state={stages[1].state}>
              {model.retrieval ? <RetrievalView r={model.retrieval} /> : <Waiting text="Ranking the functions…" active={!!activeJob && model.reproduced} />}
            </Card>
            <Card n="03" title="Generate & validate" state={stages[2].state === "pending" ? stages[3].state : stages[2].state}>
              {model.attempts.length === 0 && model.generating == null && <Waiting text="Waiting for the first patch…" active={false} />}
              <div className="attempts">
                {model.attempts.map((a) => (
                  <AttemptCard key={a.index} a={a} />
                ))}
                {model.generating != null && activeJob && <Waiting text={`Attempt ${model.generating + 1}: the model is writing a patch…`} active />}
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

/* ----------------------------------------------------------------- stages */

function pipelineStages(m: Model, done: boolean, outcome?: string) {
  const lastTest = m.attempts.at(-1)?.test;
  const anyFail = m.attempts.some((a) => a.test && a.test.status !== "pass");
  const st = (cond: boolean, active: boolean): StageState => (cond ? "done" : active && !done ? "active" : "pending");
  return [
    { name: "Reproduce", state: st(m.reproduced, true), note: m.failure ? `${m.failure.failed + m.failure.errors} failing` : "" },
    { name: "Retrieve", state: st(!!m.retrieval, m.reproduced), note: m.retrieval ? `${m.retrieval.chunks.length} suspects` : "" },
    { name: "Generate", state: st(m.attempts.length > 0 && m.generating == null, !!m.retrieval), note: m.attempts.length ? `${m.attempts.length} attempt${m.attempts.length > 1 ? "s" : ""}` : "" },
    {
      name: "Validate",
      state: (lastTest?.status === "pass" ? "done" : anyFail ? (done ? "fail" : "retry") : m.attempts.length ? "active" : "pending") as StageState,
      note: lastTest ? `${lastTest.passed} passed${lastTest.failed ? `, ${lastTest.failed} failed` : ""}` : "",
    },
    { name: "Proof", state: (done ? (outcome === "pass" ? "done" : outcome ? "fail" : "pending") : "pending") as StageState, note: done && outcome ? (outcome === "pass" ? "verified" : outcome) : "" },
  ];
}

function agentStages(m: Model, done: boolean, outcome?: string) {
  const st = (cond: boolean, active: boolean): StageState => (cond ? "done" : active && !done ? "active" : "pending");
  return [
    { name: "Reproduce", state: st(m.reproduced, true), note: m.failure ? `${m.failure.failed + m.failure.errors} failing` : "" },
    { name: "Test-writer", state: st(m.repro?.status === "done" || m.steps.length > 0, m.reproduced), note: m.repro?.result ? m.repro.result.status : "" },
    { name: "Debug agent", state: (m.fallback ? "retry" : st(!!m.verdict || (done && m.steps.length > 0), m.steps.length > 0 || m.repro?.status === "done")) as StageState, note: m.steps.length ? `${m.steps.length} steps` : "" },
    { name: "Reviewer", state: st(!!m.verdict, m.steps.some((s) => s.tool === "finish")), note: m.verdict?.verdict ? String(m.verdict.verdict) : "" },
    { name: "Proof", state: (done ? (outcome === "pass" ? "done" : outcome ? "fail" : "pending") : "pending") as StageState, note: done && outcome ? (outcome === "pass" ? "verified" : outcome) : "" },
  ];
}

/* ----------------------------------------------------------------- pieces */

function Card({ n, title, state, children }: { n: string; title: string; state: StageState; children: React.ReactNode }) {
  return (
    <section className={`tcard ${state}`}>
      <div className="tcard-head">
        <span className="tcard-n mono">{n}</span>
        <h2>{title}</h2>
        <span className={`tcard-state ${state}`}>{state === "active" ? <span className="spinner" /> : null}</span>
      </div>
      <div className="tcard-body">{children}</div>
    </section>
  );
}

function Waiting({ text, active }: { text: string; active: boolean }) {
  return (
    <p className={`waiting ${active ? "on" : ""}`}>
      {active && <span className="spinner" />}
      {text}
    </p>
  );
}

function TestLine({ t, prefix }: { t: TestResult; prefix?: string }) {
  return (
    <p className="testline">
      {prefix && <span className="muted">{prefix}</span>}
      <span className={`chip st-${t.status === "pass" ? "success" : t.status === "timeout" ? "retry" : "error"}`}>
        <span className="dot" />
        {t.status}
      </span>
      <span className="mono small">
        {t.passed} passed · {t.failed} failed · {t.errors} errors · {t.duration_s.toFixed(2)}s
      </span>
    </p>
  );
}

function Failure({ t }: { t: TestResult }) {
  const text = stripAnsi(t.first_failure || t.output_tail || "").trim();
  return (
    <>
      <TestLine t={t} prefix="Tests on the buggy code:" />
      {text && <pre className="code-block err-block">{text}</pre>}
    </>
  );
}

function RetrievalView({ r }: { r: Retrieval }) {
  const max = Math.max(...r.chunks.map((c) => c.score), 1e-9);
  return (
    <>
      <p className="muted small">
        {r.method} · {r.seconds.toFixed(2)}s
      </p>
      <ol className="suspects">
        {r.chunks.map((c) => (
          <li key={c.chunk.chunk_id}>
            <details>
              <summary>
                <span className="mono s-rank">#{c.rank}</span>
                <span className="mono s-name">{c.chunk.qualname}()</span>
                <span className="s-file">
                  {c.chunk.file}:{c.chunk.start_line}
                </span>
                <span className="s-bar">
                  <i style={{ width: `${(c.score / max) * 100}%` }} />
                </span>
                <span className="mono s-score">{c.score.toFixed(3)}</span>
                <span className="s-src">
                  {c.sources.map((s) => (
                    <span key={s} className="src-tag">
                      {s}
                    </span>
                  ))}
                </span>
              </summary>
              <pre className="code-block src">{c.chunk.source}</pre>
            </details>
          </li>
        ))}
      </ol>
    </>
  );
}

function explanation(a: Attempt): string {
  const line = a.response?.text.split("\n").find((l) => l.trim().toLowerCase().startsWith("explanation:"));
  return line ? line.trim().slice("explanation:".length).trim() : "";
}

function AttemptCard({ a }: { a: Attempt }) {
  const ex = explanation(a);
  return (
    <article className={`attempt ${a.test?.status === "pass" ? "ok" : a.test ? "bad" : ""}`}>
      <header>
        <h3>Attempt {a.index + 1}</h3>
        {a.target && <span className="mono small muted">{a.target.split("::").pop()}()</span>}
        {a.response && (
          <span className="mono small muted attempt-meta">
            {a.response.prompt_tokens}/{a.response.completion_tokens} tokens · {a.response.seconds.toFixed(1)}s
          </span>
        )}
      </header>
      {ex && <p className="attempt-ex">{ex}</p>}
      {a.parse_error ? <Note tone="error">The reply had no usable patch: {a.parse_error}</Note> : <Diff text={a.diff} />}
      {a.test && <TestLine t={a.test} />}
      {a.test && a.test.status !== "pass" && a.test.first_failure && (
        <details>
          <summary>Error sent back to the model</summary>
          <pre className="code-block err-block">{stripAnsi(a.test.first_failure)}</pre>
        </details>
      )}
    </article>
  );
}

function Step({ s }: { s: AgentStep }) {
  const args = Object.entries(s.args)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(", ");
  return (
    <li className={`step ${s.valid ? "" : "invalid"}`}>
      <span className="step-n mono">{s.index + 1}</span>
      <div className="step-body">
        {s.thought && <p className="step-thought">{s.thought}</p>}
        <p className="mono step-call">
          <span className="step-tool">{s.tool}</span>({args.length > 160 ? args.slice(0, 160) + "…" : args})
        </p>
        {s.observation && (
          <details>
            <summary>Observation</summary>
            <pre className="code-block src">{stripAnsi(s.observation)}</pre>
          </details>
        )}
      </div>
    </li>
  );
}

function VerdictView({ v }: { v: Verdict }) {
  const ok = String(v.verdict ?? "").toLowerCase().startsWith("approve");
  return (
    <div className="verdict">
      <span className={`chip st-${ok ? "success" : "error"}`}>
        <span className="dot" />
        {String(v.verdict ?? "verdict")}
      </span>
      {v.reason && <p>{String(v.reason)}</p>}
    </div>
  );
}

function FinalCard({ job }: { job: Job }) {
  const r = job.result!;
  const pass = r.status === "pass";
  const [copied, setCopied] = useState(false);
  const download = () => {
    const blob = new Blob([r.final_diff], { type: "text/x-diff" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nivaran-${r.bug_id.replace(/[^\w-]+/g, "_")}.patch`;
    a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <section className={`final ${pass ? "ok" : "bad"}`} aria-labelledby="final-title">
      <div className="final-head">
        <div>
          <p className="eyebrow-line">Result</p>
          <h2 id="final-title" className="font-display">
            {pass ? "Fixed, and the tests prove it." : r.status === "timeout" ? "Timed out." : "No verified fix this time."}
          </h2>
        </div>
        <dl className="final-stats">
          <div>
            <dt>Model calls</dt>
            <dd>{r.llm_calls}</dd>
          </div>
          <div>
            <dt>Tokens in / out</dt>
            <dd>
              {r.tokens_in.toLocaleString()} / {r.tokens_out.toLocaleString()}
            </dd>
          </div>
          <div>
            <dt>Time</dt>
            <dd>{r.seconds.toFixed(1)}s</dd>
          </div>
        </dl>
      </div>
      {r.error && <Note tone="error">{r.error}</Note>}
      {r.final_diff ? (
        <>
          <Diff text={r.final_diff} className="final-diff" />
          <div className="final-actions">
            <button className="btn btn-dark btn-sm" onClick={download}>
              Download patch
            </button>
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await navigator.clipboard.writeText(r.final_diff).catch(() => {});
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              {copied ? "Copied" : "Copy diff"}
            </button>
            <a className="btn btn-ghost btn-sm" {...linkProps("/app")}>
              New repair
            </a>
          </div>
        </>
      ) : (
        <a className="btn btn-dark btn-sm" {...linkProps("/app")}>
          Try other settings
        </a>
      )}
    </section>
  );
}
