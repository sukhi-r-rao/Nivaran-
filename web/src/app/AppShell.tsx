import { useCallback, useEffect, useState } from "react";
import { api, ApiError, password, type Job, type Status } from "../api";
import { linkProps } from "../router";
import { Logo } from "../ui/Logo";
import { NewRepair } from "./NewRepair";
import { RunView } from "./RunView";
import { History } from "./History";
import { ResultsPage } from "./ResultsPage";
import { SystemPage } from "./SystemPage";
import "./app.css";

const NAV = [
  { to: "/app", label: "New repair", icon: "plus" },
  { to: "/app/history", label: "History", icon: "clock" },
  { to: "/app/results", label: "Results", icon: "chart" },
  { to: "/app/system", label: "System", icon: "pulse" },
];

function Icon({ name }: { name: string }) {
  const p: Record<string, React.ReactNode> = {
    plus: <path d="M10 4v12M4 10h12" />,
    clock: (
      <>
        <circle cx="10" cy="10" r="7" />
        <path d="M10 6v4l3 2" />
      </>
    ),
    chart: <path d="M4 16V9M8.5 16V4M13 16v-5M17 16V7" />,
    pulse: <path d="M2 10h4l2-5 4 10 2-5h4" />,
  };
  return (
    <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {p[name]}
    </svg>
  );
}

export default function AppShell({ path }: { path: string }) {
  const [auth, setAuth] = useState<"checking" | "ok" | "login" | "offline">("checking");
  const [authError, setAuthError] = useState("");
  const [status, setStatus] = useState<Status | null>(null);
  const [active, setActive] = useState<Job[]>([]);
  const [menu, setMenu] = useState(false);

  const check = useCallback(async () => {
    try {
      const a = await api.auth();
      if (!a.password_required) return setAuth("ok");
      if (!password.get()) return setAuth("login");
      await api.status();
      setAuth("ok");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        password.clear();
        setAuth("login");
      } else {
        setAuth("offline");
        setAuthError((e as Error).message);
      }
    }
  }, []);

  useEffect(() => {
    document.title = "Nivaran · App";
    check();
  }, [check]);

  // Sidebar: system status and running jobs, refreshed every few seconds.
  useEffect(() => {
    if (auth !== "ok") return;
    let stop = false;
    const tick = async () => {
      try {
        const [s, jobs] = await Promise.all([api.status(), api.repairs()]);
        if (stop) return;
        setStatus(s);
        setActive(jobs.filter((j) => j.status === "running" || j.status === "queued"));
      } catch {
        /* shown on the pages themselves */
      }
    };
    tick();
    const id = setInterval(tick, 5000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, [auth]);

  useEffect(() => setMenu(false), [path]);

  if (auth === "checking") return <div className="app-boot" />;
  if (auth === "login") return <Login onDone={check} />;
  if (auth === "offline") return <Offline message={authError} retry={check} />;

  let page: React.ReactNode;
  const m = path.match(/^\/app\/repairs\/([\w-]+)$/);
  if (m) page = <RunView id={m[1]} />;
  else if (path === "/app/history") page = <History />;
  else if (path === "/app/results") page = <ResultsPage />;
  else if (path === "/app/system") page = <SystemPage />;
  else page = <NewRepair status={status} />;

  return (
    <div className="app">
      <a className="skip-link" href="#app-main">
        Skip to content
      </a>
      <aside className={`side on-dark ${menu ? "open" : ""}`}>
        <div className="side-top">
          <a className="side-logo" {...linkProps("/")}>
            <Logo /> Nivaran
          </a>
          <button type="button" className="side-menu" aria-expanded={menu} onClick={() => setMenu((x) => !x)}>
            {menu ? "Close" : "Menu"}
          </button>
        </div>
        <nav className="side-nav" aria-label="App">
          {NAV.map((n) => {
            const on = n.to === "/app" ? path === "/app" || path === "/app/" : path.startsWith(n.to);
            return (
              <a key={n.to} className={on ? "on" : ""} aria-current={on ? "page" : undefined} {...linkProps(n.to)}>
                <Icon name={n.icon} />
                {n.label}
              </a>
            );
          })}
        </nav>
        {active.length > 0 && (
          <div className="side-active">
            <p className="side-label">Running</p>
            {active.map((j) => (
              <a key={j.id} {...linkProps(`/app/repairs/${j.id}`)}>
                <span className={j.status === "running" ? "spinner" : "dot"} />
                <span className="mono">{j.title}</span>
              </a>
            ))}
          </div>
        )}
        <div className="side-status">
          <p className="side-label">System</p>
          <StatusLine ok={status?.llm_ok} label="Local model" />
          <StatusLine ok={status?.docker} label="Docker sandbox" />
          <StatusLine ok={status?.api_key} label="API model" off="not set" />
          <a className="side-site" {...linkProps("/")}>
            ← Back to the site
          </a>
        </div>
      </aside>
      <main id="app-main" className="app-main">
        {page}
      </main>
    </div>
  );
}

function StatusLine({ ok, label, off = "offline" }: { ok?: boolean; label: string; off?: string }) {
  const s = ok === undefined ? "…" : ok ? "ready" : off;
  return (
    <p className="status-line">
      <span className={`dot ${ok === undefined ? "" : ok ? "ok" : "bad"}`} />
      {label}
      <span>{s}</span>
    </p>
  );
}

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="gate on-dark">
      <form
        className="gate-card"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setErr("");
          password.set(pw);
          try {
            await api.status();
            onDone();
          } catch (x) {
            password.clear();
            setErr(x instanceof ApiError && x.status === 401 ? "Wrong password." : (x as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <Logo size={34} />
        <h1 className="font-display">Nivaran</h1>
        <p>This server is protected with a password.</p>
        <label className="field">
          <span>Password</span>
          <input type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" />
        </label>
        {err && <p className="form-error">{err}</p>}
        <button className="btn btn-primary" disabled={busy || !pw}>
          {busy ? "Checking…" : "Log in"}
        </button>
      </form>
    </div>
  );
}

function Offline({ message, retry }: { message: string; retry: () => void }) {
  return (
    <div className="gate on-dark">
      <div className="gate-card">
        <Logo size={34} />
        <h1 className="font-display">The server is not running</h1>
        <p>{message}</p>
        <pre className="code-block">python -m nivaran.server</pre>
        <div className="gate-actions">
          <button className="btn btn-primary" onClick={retry}>
            Try again
          </button>
          <a className="btn btn-ghost" {...linkProps("/")}>
            Back to the site
          </a>
        </div>
      </div>
    </div>
  );
}
