// Builds the landing page's data-driven HTML from site.json. Pure functions (no DOM), so the
// same code fills index.html at build time (vite.config.ts) and runs in the unit tests.
//   {{path}} or {{path|filter}}  a value from site.json, or a "pending" mark when it is null
//   <!--@name-->                 a block from the renderers below
import type { DatasetId, Run, SiteData, Step, TestSummary } from "../data/types";

export const esc = (s: unknown): string =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

export const PENDING = '<span class="pending" title="Not in results/ yet">pending</span>';

export function get(data: unknown, path: string): unknown {
  let cur: unknown = data;
  for (const key of path.split(".")) {
    if (cur == null) return undefined;
    if (key === "length" && Array.isArray(cur)) return cur.length;
    cur = (cur as Record<string, unknown>)[key];
  }
  return cur;
}

const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];

export const filters: Record<string, (v: unknown) => string> = {
  pct: (v) => `${Math.round(Number(v) * 100)}%`,
  words: (v) => WORDS[Number(v)] ?? String(v),
  Words: (v) => {
    const w = WORDS[Number(v)] ?? String(v);
    return w.charAt(0).toUpperCase() + w.slice(1);
  },
  stars: (v) => (Number(v) > 0 ? `★ ${Number(v)}` : ""),
  url: (v) => esc(v),
};

/** Replaces {{path|filter}} tokens; null or missing values become the pending mark. */
export function fill(html: string, data: SiteData): string {
  return html.replace(/\{\{\s*([\w.+-]+)\s*(?:\|\s*(\w+)\s*)?\}\}/g, (_m, path: string, filter?: string) => {
    const v = get(data, path);
    if (v === null || v === undefined) return filter === "stars" ? "" : PENDING;
    if (filter) {
      const f = filters[filter];
      if (!f) throw new Error(`unknown filter: ${filter}`);
      return f(v);
    }
    return esc(v);
  });
}

// ------------------------------------------------------------------ small parts

export const BADGE: Record<DatasetId, { text: string; tone: number; label: string }> = {
  quixbugs: { text: "QB", tone: 1, label: "QuixBugs" },
  planted: { text: "PL", tone: 4, label: "Planted" },
  bugsinpy: { text: "BP", tone: 3, label: "BugsInPy" },
};

export const badge = (ds: DatasetId) =>
  `<span class="ui-avatar" data-tone="${BADGE[ds].tone}" aria-hidden="true">${BADGE[ds].text}</span>`;

export const tries = (n: number) => `${n} ${n === 1 ? "try" : "tries"}`;
export const statusWord = (r: Run) => (r.status === "kept" ? "Kept" : "No patch");
export const statusClass = (r: Run) => (r.status === "kept" ? "is-done" : "is-you");
export const sourceWord = (r: Run) =>
  r.source === "trial" ? "trial run" : r.source === "app" ? "web app run" : "experiment run";

export function duration(s: number): string {
  if (s < 90) return `${s} s`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  return r ? `${m} min ${r} s` : `${m} min`;
}

export const stepOf = <K extends Step["kind"]>(run: Run, kind: K) =>
  run.steps.find((s) => s.kind === kind) as Extract<Step, { kind: K }> | undefined;
export const stepsOf = <K extends Step["kind"]>(run: Run, kind: K) =>
  run.steps.filter((s) => s.kind === kind) as Extract<Step, { kind: K }>[];

export const total = (t: TestSummary | null | undefined) => (t ? t.passed + t.failed : 0);

// ------------------------------------------------------------------ Python, lightly coloured

const KW = new Set(
  "def return if else elif for while in not and or is None True False import from as class try except finally with raise pass break continue lambda yield assert global nonlocal del async await".split(" "),
);

export function highlight(code: string): string {
  const out: string[] = [];
  const re = /("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|#.*$|\b\d+(?:\.\d+)?\b|[A-Za-z_]\w*|\s+|.)/g;
  let m: RegExpExecArray | null;
  const tokens: string[] = [];
  while ((m = re.exec(code))) tokens.push(m[0]);
  tokens.forEach((t, i) => {
    const next = tokens.slice(i + 1).find((x) => x.trim() !== "");
    if (/^["']/.test(t)) out.push(`<span class="s">${esc(t)}</span>`);
    else if (t.startsWith("#")) out.push(`<span class="c">${esc(t)}</span>`);
    else if (/^\d/.test(t)) out.push(`<span class="n">${esc(t)}</span>`);
    else if (KW.has(t)) out.push(`<span class="k">${esc(t)}</span>`);
    else if (/^[A-Za-z_]/.test(t) && next === "(") out.push(`<span class="f">${esc(t)}</span>`);
    else out.push(esc(t));
  });
  return out.join("");
}

// ------------------------------------------------------------------ unified diffs

export interface DiffLine {
  type: "ctx" | "add" | "del";
  old: number | null;
  new: number | null;
  text: string;
}

export interface Hunk {
  header: string;
  lines: DiffLine[];
}

export function parseDiff(diff: string): { file: string | null; hunks: Hunk[] } {
  let file: string | null = null;
  const hunks: Hunk[] = [];
  let o = 0;
  let n = 0;
  for (const ln of diff.split("\n")) {
    if (ln.startsWith("+++ ")) file = ln.slice(4).replace(/^b\//, "").trim();
    else if (ln.startsWith("--- ")) continue;
    else if (ln.startsWith("@@")) {
      const m = /@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)/.exec(ln);
      o = m ? Number(m[1]) : 1;
      n = m ? Number(m[2]) : 1;
      hunks.push({ header: ln, lines: [] });
    } else if (hunks.length) {
      const h = hunks[hunks.length - 1];
      if (ln.startsWith("+")) h.lines.push({ type: "add", old: null, new: n++, text: ln.slice(1) });
      else if (ln.startsWith("-")) h.lines.push({ type: "del", old: o++, new: null, text: ln.slice(1) });
      else if (ln.startsWith("\\")) continue;
      else h.lines.push({ type: "ctx", old: o++, new: n++, text: ln.slice(1) });
    }
  }
  // drop trailing blank context lines (the end of a hunk)
  for (const h of hunks) while (h.lines.length && h.lines.at(-1)!.type === "ctx" && !h.lines.at(-1)!.text.trim()) h.lines.pop();
  return { file, hunks };
}

/** The changed middle of two lines, for word marks: [prefix, oldMid, newMid, suffix]. */
export function changedSpan(a: string, b: string): [string, string, string, string] {
  let i = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) i++;
  let j = 0;
  while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
  return [a.slice(0, i), a.slice(i, a.length - j), b.slice(i, b.length - j), a.slice(a.length - j)];
}

function codeSpan(text: string, mark?: [string, string, string]): string {
  const indent = /^\s*/.exec(text)![0];
  const depth = Math.min(4, Math.floor(indent.replace(/\t/g, "    ").length / 4));
  const ind = indent ? `<span class="ui-diff__ind">${indent}</span>` : "";
  const body = mark
    ? `${highlight(mark[0].slice(indent.length))}<mark class="ui-diff__w">${esc(mark[1])}</mark>${highlight(mark[2])}`
    : highlight(text.slice(indent.length));
  return `<span class="ui-diff__code" data-i="${depth}">${ind}${body}</span>`;
}

const ln = (cls: string, o: number | null, n: number | null, code: string, attrs = "") =>
  `<div class="ui-diff__ln${cls ? " " + cls : ""}"${attrs}><i>${o ?? ""}</i><i>${n ?? ""}</i>${code}</div>`;

/** Diff lines in the diff-review fragment's markup. A one-line change gets the fragment's
 *  target / suggestion pair (its Keep animation); anything else is shown as plain +/- lines. */
export function diffLines(hunk: Hunk, thread = ""): string {
  const L = hunk.lines;
  const dels = L.filter((l) => l.type === "del");
  const adds = L.filter((l) => l.type === "add");
  const single = dels.length === 1 && adds.length === 1 && L.indexOf(adds[0]) === L.indexOf(dels[0]) + 1;
  const out: string[] = [];
  L.forEach((l, k) => {
    if (single && l === dels[0]) {
      const [pre, oldMid, newMid, post] = changedSpan(l.text, adds[0].text);
      out.push(ln("is-target", l.old, L[k + 1].new, codeSpan(l.text, [pre, oldMid, post]), " data-diff-target"));
      out.push(`<div class="ui-diff__sug" data-diff-sug>${ln("is-add", null, adds[0].new, codeSpan(adds[0].text, [pre, newMid, post]))}</div>`);
      if (thread) out.push(thread);
    } else if (single && l === adds[0]) {
      return;
    } else {
      out.push(ln(l.type === "add" ? "is-add" : l.type === "del" ? "is-del" : "", l.old, l.new, codeSpan(l.text)));
    }
  });
  if (!single && thread) out.push(thread);
  return out.join("\n");
}

// ------------------------------------------------------------------ blocks

export const slot = (d: SiteData, s: Run["slot"]) => d.runs.find((r) => r.slot === s);

function heroRows(d: SiteData): string {
  return d.runs
    .slice(0, 5)
    .map(
      (r) =>
        `<li class="ui-win__row">${badge(r.dataset)}<span class="ui-win__who">${esc(r.function)}</span>` +
        `<span class="ui-win__sub">${esc(BADGE[r.dataset].label.toLowerCase())} · ${esc(r.setup)}</span>` +
        `<span class="ui-win__st ${statusClass(r)}">${statusWord(r)}</span><span class="ui-win__age ly-cut-hide">${tries(r.attempts)}</span></li>`,
    )
    .join("\n");
}

function historyRows(d: SiteData): string {
  return d.runs
    .map((r) => {
      const change = r.status === "kept" ? ` · +${r.diffstat.add} −${r.diffstat.del}` : ` · ${tries(r.attempts)}`;
      return (
        `<li class="ui-win__row" data-run="${esc(r.id)}">${badge(r.dataset)}` +
        `<span class="ui-win__who">${esc(r.bug)}</span>` +
        `<span class="ui-win__sub">${esc(r.function)} · ${esc(r.setup)}${change}</span>` +
        `<span class="ui-win__st ${statusClass(r)}">${statusWord(r)}</span>` +
        `<span class="ui-win__age">${esc(duration(r.seconds))}</span></li>`
      );
    })
    .join("\n");
}

function heroCard(d: SiteData): string {
  const r = slot(d, "gcd");
  if (!r) return `<div class="d-card__row"><h5>Repair of gcd()</h5></div><div class="d-note__line">${PENDING}</div>`;
  const rep = stepOf(r, "reproduce");
  const rank = stepOf(r, "rank");
  const att = stepsOf(r, "attempt").at(-1);
  const pos = rank ? rank.suspects.findIndex((s) => s.name && r.function.startsWith(s.name)) + 1 : 0;
  return [
    `<div class="d-card__row"><h5>Repair of ${esc(r.function)}</h5><span class="d-chip">${statusWord(r)}</span></div>`,
    `<div class="d-note__line"><i class="warn">!</i><span><b>${rep?.summary?.failed ?? "?"} of ${total(rep?.summary)} tests fail</b> on the buggy code</span></div>`,
    rank && pos ? `<div class="d-note__line"><i>✓</i><span><b>${esc(r.function)}</b> ranked ${pos === 1 ? "first" : "#" + pos} of ${rank.suspects.length} suspects</span></div>` : "",
    att ? `<div class="d-note__line"><i>${att.ok ? "✓" : "✗"}</i><span>${att.ok ? `Patch kept, <b>all ${total(att.summary)} tests pass</b>` : "No patch kept"}</span></div>` : "",
  ].join("\n");
}

function gcdDiff(d: SiteData): string {
  const r = slot(d, "gcd");
  const v = r && stepOf(r, "verdict");
  if (!r || !v?.diff) return `<div class="ui-diff__hunk"><span>${PENDING}</span></div>`;
  const { file, hunks } = parseDiff(v.diff);
  const att = stepsOf(r, "attempt").at(-1);
  const dir = file?.includes("/") ? file.slice(0, file.lastIndexOf("/") + 1) : "";
  const base = file ? file.slice(dir.length) : "";
  const thread =
    `<div class="ui-diff__thread"><div class="ui-diff__by"><span class="ui-avatar" data-tone="2">NV</span>` +
    `<span class="ui-diff__name">Nivaran</span><span class="ui-diff__time">${tries(r.attempts)}</span><span class="ui-spacer"></span>` +
    `<span class="ui-diff__act" data-diff-act><button class="ui-btn ui-btn--sm ui-diff__apply" type="button" tabindex="-1" data-diff-apply><span class="ui-diff__lbl">Keep patch</span><i class="ui-diff__spin" aria-hidden="true"></i></button>` +
    `<span class="ui-chip ui-diff__done"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 8.4 2.6 2.6L12 5.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>Kept</span></span></div>` +
    `<div class="ui-diff__msg">All ${total(att?.summary)} tests pass and no test file changed.</div></div>`;
  const head =
    `<div class="ui-diff__head"><svg class="ui-icon ui-diff__fold" viewBox="0 0 16 16" aria-hidden="true"><path d="m4.5 6.25 3.5 3.5 3.5-3.5"/></svg>` +
    `<span class="ui-diff__tool" aria-hidden="true"><img data-icon="python" src="assets/icons/python.svg" alt=""></span>` +
    `<span class="ui-diff__repo">${esc(r.dataset)}</span><i class="ui-diff__slash" aria-hidden="true">/</i>` +
    `<span class="ui-diff__path"><span class="ui-diff__dir">${esc(dir)}</span><b>${esc(base)}</b></span><span class="ui-spacer"></span>` +
    `<span class="ui-diff__stat"><b class="is-add"><span class="ui-diff__was">+0</span><span class="ui-diff__now">+${r.diffstat.add}</span></b>` +
    `<b class="is-del"><span class="ui-diff__was">&minus;0</span><span class="ui-diff__now">&minus;${r.diffstat.del}</span></b>` +
    `<span class="ui-diff__bar" aria-hidden="true"><i class="is-add"></i><i class="is-del"></i></span></span></div>`;
  return (
    head +
    hunks
      .map((h) => {
        const sig = /@@[^@]*@@\s*(.*)/.exec(h.header)?.[1] ?? "";
        const m = /@@ (-\S+ \+\S+) @@/.exec(h.header);
        return `<div class="ui-diff__hunk"><span>@@ ${esc(m?.[1] ?? "")} @@</span> <em class="ui-diff__sig">${esc(sig)}</em></div><div class="ui-diff__lines">${diffLines(h, thread)}</div>`;
      })
      .join("\n")
  );
}

/** Test files named in the failing output (Nivaran never edits them). */
export function testFiles(run: Run): string[] {
  const rep = stepOf(run, "reproduce");
  const found = new Set<string>();
  for (const m of (rep?.output ?? "").matchAll(/([\w./\\-]*test[\w-]*\.py)/g)) found.add(m[1].replace(/\\/g, "/"));
  return [...found].filter((f) => !run.files.includes(f));
}

function terminal(d: SiteData): string {
  const r = slot(d, "gcd");
  if (!r) return `<div class="ui-term__ln">${PENDING}</div>`;
  const att = stepsOf(r, "attempt").at(-1);
  const n = total(att?.summary);
  const tick = '<svg class="ui-term__tick" viewBox="0 0 16 16" aria-hidden="true"><path d="m3.5 8.4 2.8 2.8 6.2-6.4"/></svg>';
  const name = r.bug.split("/")[1];
  const rows = [
    ...r.files.map((f) => `<div class="ui-term__ln ui-term__log" data-term-out data-term-step>${tick}<span class="ui-term__path">${esc(f)}</span><span class="ui-term__n">patched</span><span class="ui-term__t">+${r.diffstat.add} −${r.diffstat.del}</span></div>`),
    ...testFiles(r).map((f) => `<div class="ui-term__ln ui-term__log" data-term-out data-term-step>${tick}<span class="ui-term__path">${esc(f)}</span><span class="ui-term__n">unchanged</span><span class="ui-term__t"></span></div>`),
  ];
  return [
    `<div class="ui-term__ln ui-term__cmd"><span class="ui-term__cwd">~/<span class="ui-term__up">${esc(r.dataset)}/</span>${esc(name)}</span><span class="ui-term__sig">$</span><span class="ui-term__typed" data-term-cmd>pytest -q</span></div>`,
    `<div class="ui-term__ln ui-term__meter" data-term-out data-term-meter><span class="ui-term__bar" style="--p:1"><i></i></span><span class="ui-term__count" data-term-count>${att?.summary?.passed ?? 0} of ${n} tests</span></div>`,
    ...rows,
    `<div class="ui-term__ln ui-term__gap" data-term-out aria-hidden="true"></div>`,
    `<div class="ui-term__ln ui-term__sum" data-term-out><span class="ui-term__key">Tests</span><span class="ui-term__val">${att?.summary?.passed ?? 0} passed</span><span class="ui-term__dim">(${n})</span></div>`,
    `<div class="ui-term__ln ui-term__done" data-term-out data-term-done><span class="ui-term__ok"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4.5 8.3 2.4 2.4 4.6-5"/></svg></span><b>${statusWord(r)}</b><span class="ui-term__dim">${r.status === "kept" ? "patch kept" : "nothing kept"}</span></div>`,
    `<div class="ui-term__ln ui-term__cmd" data-term-next><span class="ui-term__cwd">~/<span class="ui-term__up">${esc(r.dataset)}/</span>${esc(name)}</span><span class="ui-term__sig">$</span><span class="ui-term__typed"></span><i class="ui-term__caret" aria-hidden="true"></i></div>`,
  ].join("\n");
}

const CHECK = '<svg viewBox="0 0 16 16"><path d="m4.5 8.2 2.3 2.3 4.7-5"/></svg>';
const CROSS = '<svg viewBox="0 0 16 16"><path d="M5.2 5.2l5.6 5.6M10.8 5.2l-5.6 5.6"/></svg>';

/** A run where a failing patch went back to the model and a later one passed. */
export const feedbackRun = (d: SiteData) =>
  d.runs.find((r) => r.status === "kept" && stepsOf(r, "attempt").length >= 2 && stepsOf(r, "attempt").some((a) => !a.ok));

function feedbackCard(d: SiteData): string {
  const r = feedbackRun(d);
  if (!r) {
    return (
      `<div class="ui-checks__head"><div class="ui-title">A repair with a retry</div><span class="ui-spacer"></span><div class="ui-meta">${PENDING}</div></div>` +
      `<p class="pending-note">No logged run has needed a second patch yet. The B4 setups, which send test errors back, are still to run.</p>`
    );
  }
  const items = [`<li class="ui-check is-done"><span class="ui-check__box">${CHECK}</span><span class="ui-check__label">Bug reproduced, ${stepOf(r, "reproduce")?.summary?.failed ?? "?"} tests fail</span></li>`];
  stepsOf(r, "attempt").forEach((a, k) => {
    items.push(
      `<li class="ui-check is-done"${a.ok ? "" : " data-fail"}><span class="ui-check__box">${a.ok ? CHECK : CROSS}</span><span class="ui-check__label">Patch ${k + 1}: ${a.ok ? `all ${total(a.summary)} tests pass` : `${a.summary?.failed ?? "?"} tests fail`}</span></li>`,
    );
  });
  return (
    `<div class="ui-checks__head"><div class="ui-title">Repair of ${esc(r.function)}</div><span class="ui-spacer"></span><div class="ui-meta">${tries(r.attempts)}</div></div>` +
    `<div class="ui-checks__bar"><i style="--k:1"></i></div><ul class="ui-checks__list">${items.join("")}</ul>`
  );
}

function reviewCard(d: SiteData): string {
  const r = d.runs.find((x) => stepOf(x, "review"));
  const head = `<div class="ui-head"><span class="ui-agent" aria-hidden="true"></span><div class="ui-title">Reviewer</div><span class="ui-meta">B5+ · automatic</span></div>`;
  if (!r) {
    return (
      head +
      `<dl class="verdict__body"><div><dt>Patch</dt><dd>${PENDING}</dd></div><div><dt>Verdict</dt><dd>${PENDING}</dd></div>` +
      `<div><dt>Reason</dt><dd>No logged run has been through the reviewer yet. The B5+ setups are still to run.</dd></div></dl>`
    );
  }
  const rv = stepOf(r, "review")!;
  const ok = (rv.verdict ?? "").toLowerCase().startsWith("approve");
  return (
    head +
    `<dl class="verdict__body"><div><dt>Patch</dt><dd><code>${esc(r.files[0] ?? r.bug)}</code> · +${r.diffstat.add} −${r.diffstat.del}</dd></div>` +
    `<div><dt>Verdict</dt><dd><span class="verdict__chip ${ok ? "is-ok" : "is-no"}">${ok ? "Approve" : "Reject"}</span></dd></div>` +
    `<div><dt>Reason</dt><dd>${esc(rv.reason)}</dd></div></dl>`
  );
}

export const blocks: Record<string, (d: SiteData) => string> = {
  "hero-rows": heroRows,
  "hero-card": heroCard,
  "history-rows": historyRows,
  "gcd-diff": gcdDiff,
  terminal,
  "feedback-card": feedbackCard,
  "review-card": reviewCard,
};

export function registerBlock(name: string, fn: (d: SiteData) => string) {
  blocks[name] = fn;
}

/** The whole page: blocks first, then values. */
export function renderPage(html: string, data: SiteData): string {
  const withBlocks = html.replace(/<!--@([\w-]+)-->/g, (_m, name: string) => {
    const fn = blocks[name];
    if (!fn) throw new Error(`unknown block: ${name}`);
    return fn(data);
  });
  return fill(withBlocks, data);
}
