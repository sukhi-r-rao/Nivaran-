import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Bug, type BugDetail, type Status } from "../api";
import { navigate } from "../router";
import { Segmented, PageHead, Note } from "./ui";

const RETRIEVERS = [
  { v: "hybrid", label: "Hybrid (trace + BM25 + embeddings)" },
  { v: "plain_rag", label: "Plain RAG (embeddings only)" },
  { v: "whole_file", label: "Whole file" },
  { v: "none", label: "No code context" },
];

export function NewRepair({ status }: { status: Status | null }) {
  const [source, setSource] = useState<"bench" | "upload">("bench");
  const [bugs, setBugs] = useState<Bug[] | null>(null);
  const [loadError, setLoadError] = useState("");
  const [query, setQuery] = useState("");
  const [dataset, setDataset] = useState("all");
  const [picked, setPicked] = useState<string | null>(null);
  const [detail, setDetail] = useState<BugDetail | null>(null);
  const [mode, setMode] = useState<"Pipeline" | "Agent">("Pipeline");
  const [retriever, setRetriever] = useState("hybrid");
  const [rounds, setRounds] = useState(3);
  const [model, setModel] = useState<"Local" | "API">("Local");
  const [file, setFile] = useState<File | null>(null);
  const [desc, setDesc] = useState("");
  const [testCmd, setTestCmd] = useState("pytest");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.bugs().then(
      (b) => {
        setBugs(b);
        setPicked((p) => p ?? b.find((x) => x.bug_id === "quixbugs/gcd")?.bug_id ?? b[0]?.bug_id ?? null);
      },
      (e) => setLoadError(e.message),
    );
  }, []);

  useEffect(() => {
    if (!picked) return;
    setDetail(null);
    let live = true;
    api.bug(picked).then((d) => live && setDetail(d), () => {});
    return () => {
      live = false;
    };
  }, [picked]);

  const datasets = useMemo(() => ["all", ...Array.from(new Set((bugs ?? []).map((b) => b.dataset)))], [bugs]);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (bugs ?? []).filter(
      (b) => (dataset === "all" || b.dataset === dataset) && (!q || b.bug_id.toLowerCase().includes(q) || (b.buggy_function ?? "").toLowerCase().includes(q)),
    );
  }, [bugs, query, dataset]);

  const canRun = source === "bench" ? !!picked : !!file && desc.trim().length > 0;
  const blocked = model === "Local" && status && !status.llm_ok ? status.llm_msg : model === "API" && status && !status.api_key ? "Set NIVARAN_API_KEY to use the API model." : "";

  const run = async () => {
    setBusy(true);
    setError("");
    const settings = { mode, model, retriever, rounds };
    try {
      const job =
        source === "bench"
          ? await api.start({ bug_id: picked!, ...settings })
          : await api.upload(file!, { description: desc, test_cmd: testCmd, ...settings });
      navigate(`/app/repairs/${job.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHead kicker="New repair" title="Pick a bug, then let the tests decide." />
      <div className="new-grid">
        <section className="panel" aria-labelledby="src-title">
          <div className="panel-head">
            <h2 id="src-title">Bug</h2>
            <Segmented
              label="Source"
              value={source}
              onChange={(v) => setSource(v as "bench" | "upload")}
              options={[
                { v: "bench", label: "Benchmark" },
                { v: "upload", label: "Upload project" },
              ]}
            />
          </div>

          {source === "bench" ? (
            <>
              <div className="bug-filters">
                <input className="input" type="search" placeholder="Search bugs or functions" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search bugs" />
                <div className="pills" role="group" aria-label="Dataset">
                  {datasets.map((d) => (
                    <button key={d} type="button" className={`pill ${d === dataset ? "on" : ""}`} aria-pressed={d === dataset} onClick={() => setDataset(d)}>
                      {d}
                    </button>
                  ))}
                </div>
              </div>
              {loadError && <Note tone="error">{loadError}</Note>}
              {!bugs && !loadError && <p className="muted">Loading bugs…</p>}
              {bugs && bugs.length === 0 && (
                <Note tone="retry">
                  No verified benchmark bugs on this machine yet. Run <code>python scripts/fetch_quixbugs.py</code> and{" "}
                  <code>python scripts/verify_quixbugs.py</code>.
                </Note>
              )}
              <ul className="bug-list" role="listbox" aria-label="Bugs">
                {shown.map((b) => (
                  <li key={b.bug_id}>
                    <button type="button" role="option" aria-selected={b.bug_id === picked} className={`bug ${b.bug_id === picked ? "on" : ""}`} onClick={() => setPicked(b.bug_id)}>
                      <span className="bug-id mono">{b.bug_id.split("/")[1]}</span>
                      <span className="bug-meta">
                        {b.dataset} · {b.buggy_file}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <p className="muted small">{shown.length} bugs</p>
            </>
          ) : (
            <div className="upload">
              <button
                type="button"
                className={`drop ${file ? "has" : ""}`}
                onClick={() => fileInput.current?.click()}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const f = e.dataTransfer.files[0];
                  if (f) setFile(f);
                }}
              >
                <strong>{file ? file.name : "Drop a .zip of your project"}</strong>
                <span>{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB · click to change` : "or click to choose · up to 50 MB"}</span>
              </button>
              <input ref={fileInput} type="file" accept=".zip" hidden onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              <label className="field">
                <span>What goes wrong? (required)</span>
                <textarea className="input" rows={4} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="The last page of results is one item short when…" />
              </label>
              <label className="field">
                <span>Test command</span>
                <input className="input mono" value={testCmd} onChange={(e) => setTestCmd(e.target.value)} />
              </label>
              <Note tone="neutral">Uploaded code is untrusted: its tests run only in the Docker sandbox, without network.</Note>
              {status && !status.docker && <Note tone="error">Docker is not running. Start Docker Desktop to repair uploaded projects.</Note>}
            </div>
          )}
        </section>

        <div className="new-side">
          <section className="panel" aria-labelledby="set-title">
            <div className="panel-head">
              <h2 id="set-title">Settings</h2>
            </div>
            <div className="field">
              <span>Mode</span>
              <Segmented
                label="Mode"
                value={mode}
                onChange={(v) => setMode(v as "Pipeline" | "Agent")}
                options={[
                  { v: "Pipeline", label: "Pipeline" },
                  { v: "Agent", label: "Agent" },
                ]}
              />
              <small className="muted">
                {mode === "Pipeline"
                  ? "Reproduce, retrieve, generate, validate, retry."
                  : "Test-writer, then the debug agent (up to 10 steps), then the reviewer. Falls back to the pipeline if the agent gets stuck."}
              </small>
            </div>
            {mode === "Pipeline" && (
              <>
                <label className="field">
                  <span>Retrieval</span>
                  <select className="input" value={retriever} onChange={(e) => setRetriever(e.target.value)}>
                    {RETRIEVERS.map((r) => (
                      <option key={r.v} value={r.v}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="field">
                  <span>Feedback rounds</span>
                  <Segmented
                    label="Feedback rounds"
                    value={String(rounds)}
                    onChange={(v) => setRounds(Number(v))}
                    options={[
                      { v: "0", label: "0" },
                      { v: "1", label: "1" },
                      { v: "3", label: "3" },
                    ]}
                  />
                </div>
              </>
            )}
            <div className="field">
              <span>Model</span>
              <Segmented
                label="Model"
                value={model}
                onChange={(v) => setModel(v as "Local" | "API")}
                options={[
                  { v: "Local", label: status ? `Local · ${status.local_model.split(":")[0]}` : "Local" },
                  { v: "API", label: "API", disabled: !!status && !status.api_key },
                ]}
              />
            </div>
            {blocked && <Note tone="error">{blocked}</Note>}
            {error && <Note tone="error">{error}</Note>}
            <button className="btn btn-dark run-btn" disabled={!canRun || busy || !!blocked} onClick={run}>
              {busy ? (
                <>
                  <span className="spinner" /> Starting…
                </>
              ) : (
                "Run repair"
              )}
            </button>
            <p className="muted small">The repair runs in the background; you can leave this page. One repair runs at a time.</p>
          </section>

          {source === "bench" && detail && (
            <section className="panel bug-detail" aria-labelledby="bug-title">
              <div className="panel-head">
                <h2 id="bug-title" className="mono">
                  {detail.bug_id}
                </h2>
              </div>
              {detail.description && <p className="bug-desc">{detail.description}</p>}
              <dl className="kv">
                <div>
                  <dt>File</dt>
                  <dd className="mono">{detail.buggy_file}</dd>
                </div>
                <div>
                  <dt>Tests</dt>
                  <dd className="mono">pytest {detail.test_cmd.join(" ")}</dd>
                </div>
              </dl>
              <details>
                <summary>Buggy source</summary>
                <pre className="code-block src">{detail.buggy_src}</pre>
              </details>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
