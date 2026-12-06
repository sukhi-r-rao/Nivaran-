import { useEffect, useMemo, useState } from "react";
import { api, type Results } from "../api";
import { Note, PageHead, Segmented } from "./ui";

const pct = (v?: string) => (v === undefined || v === "" || isNaN(Number(v)) ? null : Number(v));

export function ResultsPage() {
  const [data, setData] = useState<Results | null>(null);
  const [error, setError] = useState("");
  const [dataset, setDataset] = useState("all");

  useEffect(() => {
    api.results().then(setData, (e) => setError(e.message));
  }, []);

  const rows = useMemo(() => data?.metrics ?? [], [data]);
  const datasets = useMemo(() => ["all", ...Array.from(new Set(rows.map((r) => r.dataset).filter(Boolean)))], [rows]);
  const shown = rows.filter((r) => dataset === "all" || r.dataset === dataset);

  return (
    <div className="page">
      <PageHead kicker="Results" title="What each part adds." />
      {error && <Note tone="error">{error}</Note>}
      {data && rows.length === 0 && (
        <div className="empty">
          <p className="font-display">No experiment results yet.</p>
          <p className="muted">They appear here once the experiments have run and the report is built:</p>
          <pre className="code-block">
            {"python -m experiments.run --all\npython -m experiments.review_sheet export   # fill in the label column\npython -m experiments.review_sheet import\npython -m experiments.report"}
          </pre>
        </div>
      )}
      {rows.length > 0 && (
        <>
          <div className="table-tools">
            <Segmented label="Dataset" value={dataset} onChange={setDataset} options={datasets.map((d) => ({ v: d, label: d }))} />
            <p className="legend">
              <span>
                <i className="lg-p" /> Plausible
              </span>
              <span>
                <i className="lg-c" /> Correct
              </span>
              <span>
                <i className="lg-o" /> Overfitting
              </span>
            </p>
          </div>
          {shown.some((r) => Number(r.unreviewed || 0) > 0) && (
            <Note tone="neutral">
              Some patches are not reviewed yet, so their correct and overfitting rates show as “–”. Fill in the review sheet
              (<code>python -m experiments.review_sheet</code>) and rebuild the report.
            </Note>
          )}
          <div className="bars">
            {shown.map((r, i) => {
              const p = pct(r.plausible_rate);
              // Correct and overfitting need a human review; until then they are unknown, not 0.
              const reviewed = Number(r.unreviewed || 0) < Number(r.N || 0);
              const c = reviewed ? pct(r.correct_rate) : null;
              const o = reviewed ? pct(r.overfitting_rate) : null;
              return (
                <div key={i} className="bars-row">
                  <div className="bars-name">
                    <span className="mono">{r.config}</span>
                    <small>
                      {r.dataset} · N={r.N}
                    </small>
                  </div>
                  <div className="bars-track">
                    {[
                      ["p", p],
                      ["c", c],
                      ["o", o],
                    ].map(([k, v]) => (
                      <i key={k as string} className={`b-${k}`} style={{ width: `${((v as number | null) ?? 0) * 100}%` }} title={v == null ? "not measured" : `${Math.round((v as number) * 100)}%`} />
                    ))}
                  </div>
                  <div className="bars-val mono">
                    {p == null ? "–" : `${Math.round(p * 100)}%`} · {c == null ? "–" : `${Math.round(c * 100)}%`}
                  </div>
                </div>
              );
            })}
          </div>
          <h2 className="sub-h">All metrics</h2>
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  {Object.keys(shown[0] ?? {}).map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map((r, i) => (
                  <tr key={i}>
                    {Object.values(r).map((v, j) => (
                      <td key={j} className="mono small">
                        {v}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
