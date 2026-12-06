// Small shared pieces of the app.

export function PageHead({ kicker, title, children }: { kicker: string; title: string; children?: React.ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <p className="eyebrow-line">{kicker}</p>
        <h1 className="font-display">{title}</h1>
      </div>
      {children && <div className="page-head-side">{children}</div>}
    </header>
  );
}

export function Segmented({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { v: string; label: string; disabled?: boolean }[];
}) {
  return (
    <div className="seg" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.v}
          type="button"
          role="radio"
          aria-checked={o.v === value}
          disabled={o.disabled}
          className={o.v === value ? "on" : ""}
          onClick={() => onChange(o.v)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export type Tone = "success" | "retry" | "error" | "neutral" | "champagne";

export function Note({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <div className={`note note-${tone}`}>{children}</div>;
}

const STATUS: Record<string, { tone: Tone; label: string }> = {
  pass: { tone: "success", label: "Fixed · tests pass" },
  fail: { tone: "error", label: "Not fixed" },
  error: { tone: "error", label: "Error" },
  timeout: { tone: "retry", label: "Timed out" },
  queued: { tone: "neutral", label: "Queued" },
  running: { tone: "retry", label: "Running" },
  done: { tone: "success", label: "Done" },
  failed: { tone: "error", label: "Failed" },
  interrupted: { tone: "neutral", label: "Interrupted" },
  cancelled: { tone: "neutral", label: "Cancelled" },
};

export function StatusChip({ status, pulse }: { status: string; pulse?: boolean }) {
  const s = STATUS[status] ?? { tone: "neutral" as Tone, label: status };
  return (
    <span className={`chip st-${s.tone}`}>
      <span className={`dot ${pulse ? "animate-pulse-soft" : ""}`} />
      {s.label}
    </span>
  );
}

export function Diff({ text, className = "" }: { text: string; className?: string }) {
  if (!text.trim()) return <p className="muted">No changes.</p>;
  return (
    <pre className={`code-block diff ${className}`}>
      {text.split("\n").map((l, i) => {
        const c = l.startsWith("@@")
          ? "d-hunk"
          : l.startsWith("+++") || l.startsWith("---")
            ? "d-file"
            : l.startsWith("+")
              ? "d-add"
              : l.startsWith("-")
                ? "d-del"
                : "d-ctx";
        return (
          <span key={i} className={c}>
            {l || " "}
          </span>
        );
      })}
    </pre>
  );
}

export function ago(t: number | null | undefined): string {
  if (!t) return "–";
  const d = Date.now() / 1000 - t;
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.round(d / 60)} min ago`;
  if (d < 86400) return `${Math.round(d / 3600)} h ago`;
  return new Date(t * 1000).toLocaleString();
}

export function duration(a: number | null, b: number | null): string {
  if (!a) return "–";
  const s = (b ?? Date.now() / 1000) - a;
  return s < 60 ? `${s.toFixed(0)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

/**
 * pytest colours its output; the colour codes are not useful in the browser. They arrive
 * either as real escape bytes or as the literal text "\x1b[31m" (pytest's JUnit report).
 */
const ANSI = /(?:\u001b|\\x1b)\[[0-9;?]*[A-Za-z]/g;
export const stripAnsi = (s: string) => s.replace(ANSI, "");
