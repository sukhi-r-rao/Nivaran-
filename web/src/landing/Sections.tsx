import { useEffect, useRef, useState } from "react";
import { appPreview, benchmarks, footer, links, modes, nav, problem, results, safety, start } from "../content";
import { api, type Results as ResultsData } from "../api";
import { gsap, prefersReducedMotion, scrollToHash, useReveal } from "../lib/motion";
import { linkProps } from "../router";
import { Arrow } from "./Hero";
import { Logo } from "../ui/Logo";

/* ------------------------------------------------------------------ nav */

export function Nav() {
  const [solid, setSolid] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => setSolid(window.scrollY > window.innerHeight * 0.75);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open]);
  const go = (e: React.MouseEvent, href: string) => {
    e.preventDefault();
    setOpen(false);
    scrollToHash(href);
  };
  return (
    <header className={`lnav ${solid ? "solid" : "on-dark"} ${open ? "open" : ""}`}>
      <div className="wrap lnav-inner">
        <a href="/" className="lnav-mark" onClick={(e) => go(e, "#top")}>
          <Logo />
          Nivaran
        </a>
        <nav aria-label="Main" className="lnav-links">
          {nav.map((n) => (
            <a key={n.href} href={n.href} onClick={(e) => go(e, n.href)}>
              {n.label}
            </a>
          ))}
        </nav>
        <div className="lnav-right">
          <a className="lnav-gh" href={links.repo} target="_blank" rel="noreferrer">
            GitHub
          </a>
          <a className={`btn btn-sm ${solid ? "btn-dark" : "btn-primary"}`} {...linkProps(links.app)}>
            Open the app
          </a>
          <button type="button" className="lnav-menu" aria-expanded={open} aria-controls="lnav-sheet" onClick={() => setOpen((o) => !o)}>
            {open ? "Close" : "Menu"}
          </button>
        </div>
      </div>
      {open && (
        <nav id="lnav-sheet" aria-label="Main" className="wrap lnav-sheet">
          {nav.map((n) => (
            <a key={n.href} href={n.href} onClick={(e) => go(e, n.href)}>
              {n.label}
            </a>
          ))}
          <a href={links.repo} target="_blank" rel="noreferrer">
            GitHub
          </a>
        </nav>
      )}
    </header>
  );
}

/* ------------------------------------------------------------------ benchmarks strip */

export function Benchmarks() {
  return (
    <div className="bench" aria-label="Benchmarks">
      <div className="bench-track">
        {[...benchmarks, ...benchmarks].map((b, i) => (
          <span key={i} aria-hidden={i >= benchmarks.length}>
            {b}
            <i />
          </span>
        ))}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ problem */

const icons: Record<string, React.ReactNode> = {
  target: (
    <svg viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.4">
      <circle cx="20" cy="20" r="14" />
      <circle cx="20" cy="20" r="7" />
      <circle cx="20" cy="20" r="1.6" fill="currentColor" />
      <path d="M31 9l-8 8" />
    </svg>
  ),
  flask: (
    <svg viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.4">
      <path d="M16 6h8M17 6v10L9 31a3 3 0 0 0 2.7 4h16.6A3 3 0 0 0 31 31l-8-15V6" />
      <path d="M12.5 25h15" />
    </svg>
  ),
  eye: (
    <svg viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.4">
      <path d="M4 20s6-10 16-10 16 10 16 10-6 10-16 10S4 20 4 20z" />
      <circle cx="20" cy="20" r="5" />
    </svg>
  ),
};

export function Problem() {
  const root = useRef<HTMLElement>(null);
  useReveal(root);
  return (
    <section ref={root} className="section problem" aria-labelledby="problem-title">
      <div className="wrap">
        <div className="sec-head">
          <p className="eyebrow-line" data-reveal>
            {problem.kicker}
          </p>
          <h2 id="problem-title" className="h2 font-display" data-reveal="0.05">
            {problem.title}
          </h2>
          <p className="lede" data-reveal="0.1">
            {problem.text}
          </p>
        </div>
        <div className="problem-grid">
          {problem.items.map((it, i) => (
            <article key={it.title} className="problem-item" data-reveal={String(0.08 * i)}>
              <div className="problem-icon">{icons[it.icon]}</div>
              <h3 className="font-display">{it.title}</h3>
              <p className="problem-bad">
                <span className="chip st-error">
                  <span className="dot" />
                  Without checks
                </span>
                {it.text}
              </p>
              <p className="problem-good">
                <span className="chip st-success">
                  <span className="dot" />
                  Nivaran
                </span>
                {it.answer}
              </p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ modes */

export function Modes() {
  const root = useRef<HTMLElement>(null);
  const [tool, setTool] = useState(1);
  useReveal(root);
  const t = modes.agent.tools[tool];
  return (
    <section ref={root} id="modes" className="section modes" aria-labelledby="modes-title">
      <div className="wrap">
        <div className="sec-head">
          <p className="eyebrow-line" data-reveal>
            {modes.kicker}
          </p>
          <h2 id="modes-title" className="h2 font-display" data-reveal="0.05">
            {modes.title}
          </h2>
        </div>
        <div className="modes-grid">
          <article className="mode-card mode-pipeline" data-reveal>
            <div className="mode-head">
              <span className="chip mode-chip">01</span>
              <h3 className="font-display">{modes.pipeline.name}</h3>
            </div>
            <p>{modes.pipeline.text}</p>
            <PipelineDiagram />
            <ul className="mode-points">
              {modes.pipeline.points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
            <Fusion />
          </article>
          <article className="mode-card mode-agent on-dark" data-reveal="0.08">
            <div className="mode-head">
              <span className="chip mode-chip">02</span>
              <h3 className="font-display">{modes.agent.name}</h3>
            </div>
            <p>{modes.agent.text}</p>
            <ol className="roles">
              {modes.agent.roles.map((r, i) => (
                <li key={r.name}>
                  <span className="role-n mono">{i + 1}</span>
                  <div>
                    <h4>{r.name}</h4>
                    <p>{r.text}</p>
                  </div>
                </li>
              ))}
            </ol>
            <p className="tools-label">Debug agent tools</p>
            <div className="tools" role="tablist" aria-label="Debug agent tools">
              {modes.agent.tools.map((x, i) => (
                <button
                  key={x.name}
                  type="button"
                  role="tab"
                  aria-selected={i === tool}
                  className={`tool mono ${i === tool ? "on" : ""}`}
                  onMouseEnter={() => setTool(i)}
                  onFocus={() => setTool(i)}
                  onClick={() => setTool(i)}
                >
                  {x.name}
                </button>
              ))}
            </div>
            <pre className="tool-out mono" role="tabpanel" aria-live="polite">
              <span className="tool-call">{t.call}</span>
              {"\n"}
              <span className="tool-res">→ {t.result}</span>
            </pre>
          </article>
        </div>
      </div>
    </section>
  );
}

/** How hybrid retrieval ranks the suspects: three signals, fused by reciprocal rank. */
function Fusion() {
  const rows = [
    { sig: "Stack trace", ranks: ["paginate", "list_items", "render_page"] },
    { sig: "BM25 keywords", ranks: ["page_count", "paginate", "slice_page"] },
    { sig: "Embeddings", ranks: ["paginate", "slice_page", "page_count"] },
  ];
  return (
    <div className="fusion">
      <p className="mock-label">Hybrid retrieval · reciprocal rank fusion</p>
      {rows.map((r) => (
        <div key={r.sig} className="fusion-row">
          <span className="fusion-sig">{r.sig}</span>
          {r.ranks.map((f, i) => (
            <span key={f} className={`fusion-fn mono ${f === "paginate" ? "hit" : ""}`}>
              {i + 1}. {f}
            </span>
          ))}
        </div>
      ))}
      <div className="fusion-out">
        <span className="fusion-sig">Fused</span>
        <span className="fusion-fn mono hit">1. pages.paginate()</span>
        <span className="fusion-note">ranked first by two of three signals</span>
      </div>
    </div>
  );
}

function PipelineDiagram() {
  const steps = ["Reproduce", "Retrieve", "Generate", "Validate", "Proof"];
  return (
    <div className="pipe" aria-hidden>
      <svg className="pipe-line" viewBox="0 0 500 20" preserveAspectRatio="none">
        <line x1="10" y1="10" x2="490" y2="10" />
        <path className="pipe-retry" d="M375 10 C 375 -8, 265 -8, 265 10" />
      </svg>
      <ol>
        {steps.map((s, i) => (
          <li key={s} style={{ "--i": i } as React.CSSProperties}>
            <span className="pipe-dot" />
            {s}
          </li>
        ))}
      </ol>
    </div>
  );
}

/* ------------------------------------------------------------------ app preview */

export function AppPreview() {
  const root = useRef<HTMLElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  useReveal(root);
  useEffect(() => {
    if (prefersReducedMotion() || !frame.current) return;
    const ctx = gsap.context(() => {
      gsap.fromTo(
        frame.current,
        { rotateX: 24, scale: 0.9, y: 40 },
        { rotateX: 0, scale: 1, y: 0, ease: "none", scrollTrigger: { trigger: frame.current, start: "top 95%", end: "top 25%", scrub: 0.6 } },
      );
    }, root);
    return () => ctx.revert();
  }, []);
  return (
    <section ref={root} className="section preview" aria-labelledby="preview-title">
      <div className="wrap">
        <div className="sec-head preview-head">
          <div>
            <p className="eyebrow-line" data-reveal>
              {appPreview.kicker}
            </p>
            <h2 id="preview-title" className="h2 font-display" data-reveal="0.05">
              {appPreview.title}
            </h2>
          </div>
          <div>
            <p className="lede" data-reveal="0.1">
              {appPreview.text}
            </p>
            <a className="btn btn-dark" data-reveal="0.15" {...linkProps(links.app)}>
              {appPreview.cta}
              <Arrow />
            </a>
          </div>
        </div>
        <div className="preview-stage">
          <div ref={frame} className="preview-frame" aria-label="A picture of the Nivaran app during a repair" role="img">
            <AppMock />
          </div>
        </div>
      </div>
    </section>
  );
}

function AppMock() {
  return (
    <div className="mock" aria-hidden>
      <aside className="mock-side on-dark">
        <div className="mock-logo">
          <Logo /> Nivaran
        </div>
        {["New repair", "History", "Results", "System"].map((x, i) => (
          <span key={x} className={i === 0 ? "on" : ""}>
            {x}
          </span>
        ))}
      </aside>
      <div className="mock-main">
        <div className="mock-top">
          <span className="mono">quixbugs/gcd</span>
          <span className="chip st-success">
            <span className="dot" />
            Verified
          </span>
        </div>
        <div className="mock-rail">
          {["Reproduce", "Retrieve", "Generate", "Validate", "Proof"].map((s, i) => (
            <div key={s} className={`mock-step ${i === 3 ? "retry" : "ok"}`}>
              <span />
              {s}
            </div>
          ))}
        </div>
        <div className="mock-cols">
          <div className="mock-card">
            <p className="mock-label">Suspects</p>
            {[
              ["gcd", "0.93"],
              ["lcm", "0.41"],
              ["mod_inverse", "0.22"],
            ].map(([n, s], i) => (
              <div key={n} className="mock-row">
                <span className="mono">#{i + 1}</span>
                <span className="mono">{n}()</span>
                <span className="mock-bar">
                  <i style={{ width: `${Number(s) * 100}%` }} />
                </span>
                <span className="mono">{s}</span>
              </div>
            ))}
          </div>
          <div className="mock-card">
            <p className="mock-label">Final patch</p>
            <pre className="code-block mock-code">
              <span className="d-hunk">@@ def gcd(a, b): @@</span>
              <span className="d-ctx">{"     if b == 0:"}</span>
              <span className="d-ctx">{"         return a"}</span>
              <span className="d-del">{"-    return gcd(a % b, b)"}</span>
              <span className="d-add">{"+    return gcd(b, a % b)"}</span>
            </pre>
            <div className="mock-tests">
              {Array.from({ length: 6 }, (_, i) => (
                <i key={i} />
              ))}
              <span className="mono">6 passed</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ results */

export function Results() {
  const root = useRef<HTMLElement>(null);
  const [data, setData] = useState<ResultsData | null>(null);
  useReveal(root);
  useEffect(() => {
    api.results().then(setData, () => setData(null));
  }, []);
  // Small pilot runs (under 10 bugs) are not shown on the public page; the app lists them.
  const rows = (data?.metrics ?? []).filter((r) => Number(r.N) >= 10);
  return (
    <section ref={root} id="results" className="section results" aria-labelledby="results-title">
      <div className="wrap">
        <div className="sec-head">
          <p className="eyebrow-line" data-reveal>
            {results.kicker}
          </p>
          <h2 id="results-title" className="h2 font-display" data-reveal="0.05">
            {results.title}
          </h2>
          <p className="lede" data-reveal="0.1">
            {results.text}
          </p>
        </div>
        {rows.length > 0 ? <ResultChart rows={rows} /> : <ConfigTable />}
      </div>
    </section>
  );
}

function ConfigTable() {
  return (
    <div className="configs" data-reveal>
      <ol className="config-list">
        {results.configs.map((c) => (
          <li key={c.id}>
            <span className="config-id mono">{c.id}</span>
            <span className="config-name">{c.name}</span>
            <span className="config-text">{c.text}</span>
          </li>
        ))}
      </ol>
      <aside className="config-side">
        <p className="mock-label">Measured for each</p>
        <ul>
          {results.metrics.map((m) => (
            <li key={m}>{m}</li>
          ))}
        </ul>
        <p className="config-pending">
          <span className="chip st-retry">
            <span className="dot animate-pulse-soft" />
            Running
          </span>
          {results.pending}
        </p>
      </aside>
    </div>
  );
}

function ResultChart({ rows }: { rows: Record<string, string>[] }) {
  const num = (v?: string) => (v ? Number(v) : NaN);
  return (
    <div className="chart" role="table" aria-label="Repair rates by configuration">
      <div className="chart-legend" aria-hidden>
        <span>
          <i className="lg-plausible" /> Plausible (tests pass)
        </span>
        <span>
          <i className="lg-correct" /> Correct (reviewed)
        </span>
      </div>
      {rows.map((r, i) => {
        const p = num(r.plausible_rate);
        const reviewed = Number(r.unreviewed || 0) < Number(r.N || 0);
        const c = reviewed ? num(r.correct_rate) : NaN;
        return (
          <div key={i} className="chart-row" role="row">
            <span role="rowheader" className="mono chart-name">
              {r.config} <small>{r.dataset}</small>
            </span>
            <span role="cell" className="chart-bars">
              <i className="bar-plausible" style={{ width: `${(isNaN(p) ? 0 : p) * 100}%` }} />
              <i className="bar-correct" style={{ width: `${(isNaN(c) ? 0 : c) * 100}%` }} />
            </span>
            <span role="cell" className="mono chart-val">
              {isNaN(p) ? "–" : `${Math.round(p * 100)}%`} / {isNaN(c) ? "–" : `${Math.round(c * 100)}%`}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ safety */

export function Safety() {
  const root = useRef<HTMLElement>(null);
  useReveal(root);
  return (
    <section ref={root} id="safety" className="section safety on-dark" aria-labelledby="safety-title">
      <div className="grain" />
      <div className="wrap">
        <div className="sec-head">
          <p className="eyebrow-line" data-reveal>
            {safety.kicker}
          </p>
          <h2 id="safety-title" className="h2 font-display" data-reveal="0.05">
            {safety.title}
          </h2>
        </div>
        <div className="safety-grid">
          {safety.items.map((s, i) => (
            <article key={s.title} data-reveal={String(i * 0.06)}>
              <span className="safety-n mono">0{i + 1}</span>
              <h3 className="font-display">{s.title}</h3>
              <p>{s.text}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ start */

export function Start() {
  const root = useRef<HTMLElement>(null);
  const [copied, setCopied] = useState<number | null>(null);
  useReveal(root);
  const copy = async (i: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(i);
      setTimeout(() => setCopied(null), 1600);
    } catch {
      /* clipboard blocked: the text is still selectable */
    }
  };
  return (
    <section ref={root} id="start" className="section start" aria-labelledby="start-title">
      <div className="wrap">
        <div className="sec-head">
          <p className="eyebrow-line" data-reveal>
            {start.kicker}
          </p>
          <h2 id="start-title" className="h2 font-display" data-reveal="0.05">
            {start.title}
          </h2>
        </div>
        <ol className="start-grid">
          {start.steps.map((s, i) => (
            <li key={s.title} data-reveal={String(i * 0.06)}>
              <div className="start-head">
                <span className="mono">0{i + 1}</span>
                <h3>{s.title}</h3>
                <button type="button" className="copy" onClick={() => copy(i, s.code)}>
                  {copied === i ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="code-block">{s.code}</pre>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ footer */

export function Footer() {
  return (
    <footer className="lfoot on-dark">
      <div className="wrap">
        <div className="lfoot-top">
          <p className="lfoot-line font-display">{footer.line}</p>
          <div className="lfoot-ctas">
            <a className="btn btn-primary" {...linkProps(links.app)}>
              Open the app
              <Arrow />
            </a>
            <a className="btn btn-ghost" href={links.repo} target="_blank" rel="noreferrer">
              View the code
            </a>
          </div>
        </div>
        <p className="lfoot-word font-display" aria-hidden>
          Nivaran
        </p>
        <div className="lfoot-bottom">
          <p>{footer.credit}</p>
          <p>MIT licence</p>
        </div>
      </div>
    </footer>
  );
}
