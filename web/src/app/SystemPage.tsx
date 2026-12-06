import { useCallback, useEffect, useState } from "react";
import { api, type Status } from "../api";
import { Note, PageHead } from "./ui";

export function SystemPage() {
  const [s, setS] = useState<Status | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      setS(await api.status());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const items = s
    ? [
        { name: "Local model", ok: s.llm_ok, value: s.local_model, help: s.llm_ok ? "Ollama is running and the model is pulled." : s.llm_msg },
        { name: "Docker sandbox", ok: s.docker, value: s.docker ? "running" : "not running", help: s.docker ? "Uploaded projects and agent snippets run here, without network." : "Start Docker Desktop. Needed for uploaded projects." },
        { name: "API model", ok: s.api_key, value: s.api_model, help: s.api_key ? "NIVARAN_API_KEY is set (the key itself is never shown)." : "Optional. Set NIVARAN_API_KEY before starting the server." },
        { name: "Embeddings", ok: true, value: s.embed_model, help: "Used by meaning search in hybrid and plain RAG retrieval." },
      ]
    : [];

  return (
    <div className="page">
      <PageHead kicker="System" title="What this machine can run.">
        <button className="btn btn-ghost btn-sm" onClick={load} disabled={busy}>
          {busy ? "Checking…" : "Check again"}
        </button>
      </PageHead>
      {error && <Note tone="error">{error}</Note>}
      <div className="sys-grid">
        {items.map((i) => (
          <article key={i.name} className={`sys ${i.ok ? "ok" : "bad"}`}>
            <header>
              <span className={`dot ${i.ok ? "ok" : "bad"}`} />
              <h2>{i.name}</h2>
            </header>
            <p className="mono">{i.value}</p>
            <p className="muted small">{i.help}</p>
          </article>
        ))}
      </div>
    </div>
  );
}
