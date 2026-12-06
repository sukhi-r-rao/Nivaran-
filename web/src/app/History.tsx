import { useEffect, useMemo, useState } from "react";
import { api, type Job } from "../api";
import { linkProps, navigate } from "../router";
import { Note, PageHead, Segmented, StatusChip, ago, duration } from "./ui";

export function History() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    let stop = false;
    const load = () =>
      api.repairs().then(
        (j) => !stop && setJobs(j),
        (e) => !stop && setError(e.message),
      );
    load();
    const id = setInterval(load, 4000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, []);

  const shown = useMemo(
    () =>
      (jobs ?? []).filter((j) =>
        filter === "all" ? true : filter === "fixed" ? j.outcome === "pass" : filter === "active" ? j.status === "running" || j.status === "queued" : j.outcome !== "pass" && j.status !== "running" && j.status !== "queued",
      ),
    [jobs, filter],
  );
  const fixed = (jobs ?? []).filter((j) => j.outcome === "pass").length;
  const active = (jobs ?? []).filter((j) => j.status === "running" || j.status === "queued").length;

  return (
    <div className="page">
      <PageHead kicker="History" title="Every repair, with its evidence." />
      <div className="stats">
        <div>
          <span>Repairs</span>
          <strong className="font-display">{jobs?.length ?? "–"}</strong>
        </div>
        <div>
          <span>Fixed (tests pass)</span>
          <strong className="font-display">{jobs ? fixed : "–"}</strong>
        </div>
        <div>
          <span>Running or queued</span>
          <strong className="font-display">{jobs ? active : "–"}</strong>
        </div>
      </div>
      {error && <Note tone="error">{error}</Note>}
      <div className="table-tools">
        <Segmented
          label="Filter"
          value={filter}
          onChange={setFilter}
          options={[
            { v: "all", label: "All" },
            { v: "fixed", label: "Fixed" },
            { v: "other", label: "Not fixed" },
            { v: "active", label: "Running" },
          ]}
        />
      </div>
      {jobs && jobs.length === 0 ? (
        <div className="empty">
          <p className="font-display">No repairs yet.</p>
          <a className="btn btn-dark" {...linkProps("/app")}>
            Run the first one
          </a>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Bug</th>
                <th>Mode</th>
                <th>Model</th>
                <th>Result</th>
                <th>Time</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((j) => {
                const st = j.status === "done" && j.outcome ? j.outcome : j.status;
                return (
                  <tr key={j.id} onClick={() => navigate(`/app/repairs/${j.id}`)}>
                    <td>
                      <a className="mono" {...linkProps(`/app/repairs/${j.id}`)} onClick={(e) => {
                        e.stopPropagation();
                        linkProps(`/app/repairs/${j.id}`).onClick(e);
                      }}>
                        {j.title}
                      </a>
                    </td>
                    <td>{j.settings.mode}</td>
                    <td>{j.settings.model}</td>
                    <td>
                      <StatusChip status={st} pulse={j.status === "running"} />
                    </td>
                    <td className="mono small">{duration(j.started, j.finished)}</td>
                    <td className="muted small">{ago(j.created)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
