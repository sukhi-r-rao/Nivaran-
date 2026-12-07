// The replay's markup, as strings: the build writes the first frame into index.html (so there
// is no layout shift and it reads without JavaScript) and the browser re-renders parts of it as
// the state changes. Every value from the logs goes through esc().
import type { Run, SiteData, Step } from "../../data/types";
import { esc, PENDING } from "../html";
import { badge, duration, sourceWord, statusWord, total, tries } from "../render";

export type Tone = "ok" | "no" | "info";

export interface StepLabel {
  title: string;
  note: string;
  tone: Tone;
  mono?: boolean;
}

export function label(step: Step): StepLabel {
  switch (step.kind) {
    case "reproduce":
      return { title: "Reproduce", note: step.summary ? `${step.summary.failed} of ${total(step.summary)} tests fail` : "the test fails", tone: "no" };
    case "rank": {
      const top = step.suspects[0];
      const at = step.suspects.findIndex((s) => s.culprit) + 1;
      const where = at > 0 ? ` · culprit #${at}` : step.suspects.some((s) => s.culprit === false) ? " · culprit not in top 5" : "";
      return { title: "Rank suspects", note: top ? `${top.name}() first${where}` : "no suspects", tone: "info" };
    }
    case "context":
      return {
        title: "Context",
        note: step.method === "whole_file" ? "the whole buggy file" : step.method === "none" ? "the bug report only" : step.method,
        tone: "info",
      };
    case "tool":
      return { title: step.tool ?? "tool", note: step.valid ? "tool call" : "invalid call", tone: step.valid ? "info" : "no", mono: true };
    case "attempt": {
      const n = total(step.summary);
      const note = step.ok ? `all ${n} tests pass` : step.parse_error || !step.diff ? "no usable patch" : `${step.summary?.failed ?? "?"} of ${n} tests fail`;
      return { title: `Patch ${step.index + 1}`, note, tone: step.ok ? "ok" : "no" };
    }
    case "review":
      return { title: "Review", note: step.verdict ?? "", tone: (step.verdict ?? "").startsWith("approve") ? "ok" : "no" };
    case "verdict":
      return { title: step.kept ? "Kept" : "Nothing kept", note: step.kept ? "the patch stays" : "the code is unchanged", tone: step.kept ? "ok" : "no" };
  }
}

const ICON: Record<Tone, string> = {
  ok: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m4 8.4 2.6 2.6L12 5.4"/></svg>',
  no: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 5l6 6M11 5l-6 6"/></svg>',
  info: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="2"/></svg>',
};

const pre = (text: string, cls = "") => (text ? `<pre class="rp__pre${cls ? " " + cls : ""}" tabindex="0" aria-label="Output"><code>${esc(text)}</code></pre>` : "");

export function diffBlock(diff: string): string {
  if (!diff) return "";
  const lines = diff.split("\n").map((ln) => {
    const cls = ln.startsWith("+++") || ln.startsWith("---") ? "h" : ln.startsWith("@@") ? "at" : ln.startsWith("+") ? "add" : ln.startsWith("-") ? "del" : "";
    return `<span${cls ? ` class="d-${cls}"` : ""}>${esc(ln) || " "}</span>`;
  });
  return `<pre class="rp__pre rp__diff" tabindex="0" aria-label="Patch"><code>${lines.join("\n")}</code></pre>`;
}

/** Only the code block of a model reply (or its first lines when there is none). */
export function replyExcerpt(reply: string): string {
  const m = /```(?:python)?\n([\s\S]*?)```/.exec(reply);
  const code = m ? m[1].trimEnd() : reply;
  const rest = m ? reply.slice(m.index + m[0].length).trim() : "";
  return [code, rest ? `\n${rest.split("\n")[0]}` : ""].join("").slice(0, 900);
}

export function detail(run: Run, step: Step): string {
  const l = label(step);
  const head = `<p class="rp__dt"><span class="rp__tag is-${l.tone}">${ICON[l.tone]}${esc(l.title)}</span>${esc(l.note)}</p>`;
  switch (step.kind) {
    case "reproduce":
      return head + `<p class="rp__h">pytest output on the buggy code</p>` + (pre(step.output) || `<p>${PENDING}</p>`);
    case "rank":
      return (
        head +
        `<p class="rp__h">Top ${step.suspects.length} suspects (${esc(step.method === "hybrid" ? "stack trace, BM25 and embeddings, fused" : "embeddings")})</p>` +
        `<div class="rp__scroll"><table class="rp__table"><thead><tr><th scope="col">#</th><th scope="col">Function</th><th scope="col">File</th><th scope="col">Score</th><th scope="col">Found by</th></tr></thead><tbody>` +
        step.suspects
          .map(
            (s, i) =>
              `<tr${s.culprit ? ' class="is-culprit"' : ""}><td>${i + 1}</td><td><code>${esc(s.name)}()</code>${s.culprit ? ' <span class="rp__flag">culprit</span>' : ""}</td><td><code>${esc(s.file)}:${esc(s.lines[0])}</code></td><td>${s.score.toFixed(4)}</td><td>${esc(s.sources.join(", "))}</td></tr>`,
          )
          .join("") +
        `</tbody></table></div>`
      );
    case "context":
      return head + `<p>${step.method === "none" ? "This setup gives the model the bug report and the failing test output, and no code." : `The model gets ${step.files.map((f) => `<code>${esc(f)}</code>`).join(", ") || "the buggy file"} in full.`}</p>`;
    case "tool":
      return (
        head +
        (step.thought ? `<p class="rp__h">Thought</p><p>${esc(step.thought)}</p>` : "") +
        `<p class="rp__h">Call</p>${pre(`${step.tool}(${step.args})`)}<p class="rp__h">Result</p>${pre(step.observation) || "<p>(empty)</p>"}`
      );
    case "attempt":
      return (
        head +
        (step.target ? `<p class="rp__h">Rewrites <code>${esc(step.target.replace("::", " :: "))}</code></p>` : "") +
        (step.parse_error ? `<p>The reply had no patch that applies: ${esc(step.parse_error)}</p>` : "") +
        (step.reply ? `<p class="rp__h">Model reply (excerpt)</p>${pre(replyExcerpt(step.reply))}` : "") +
        (step.diff ? `<p class="rp__h">Patch</p>${diffBlock(step.diff)}` : "") +
        (!step.ok && step.output ? `<p class="rp__h">pytest output</p>${pre(step.output)}` : "")
      );
    case "review":
      return head + `<p>${esc(step.reason)}</p>`;
    case "verdict":
      return step.kept
        ? head + `<p>Every test passes, so the patch is kept. ${run.files.length ? `It changes ${run.files.map((f) => `<code>${esc(f)}</code>`).join(", ")} and no test file.` : ""}</p>${diffBlock(step.diff)}`
        : head + `<p>No patch passed the tests, so nothing is kept and the code stays as it was.${step.reason ? ` Reason logged: ${esc(step.reason)}.` : ""}</p>`;
  }
}

export function stepList(run: Run, index: number): string {
  return run.steps
    .map((s, i) => {
      const l = label(s);
      const state = i < index ? "is-done" : i === index ? "is-current" : "is-todo";
      return (
        `<li><button type="button" class="rp__step ${state} is-${l.tone}" data-rp-seek="${i}"${i === index ? ' aria-current="step"' : ""}>` +
        `<i aria-hidden="true">${ICON[l.tone]}</i><span class="rp__st${l.mono ? " is-mono" : ""}">${esc(l.title)}</span></button></li>`
      );
    })
    .join("");
}

export const meta = (r: Run) =>
  [r.setup, sourceWord(r), r.model, r.date, duration(r.seconds)].filter(Boolean).map((x) => esc(x)).join(" · ");

const SLOT_NAME: Record<string, string> = { gcd: "Pipeline, kept", agent: "Agent", planted: "Planted bug", nopatch: "No patch" };

export function picker(d: SiteData, current: string): string {
  const runs = d.runs.filter((r) => r.slot);
  const cur = d.runs.find((r) => r.id === current);
  if (cur && !cur.slot) runs.push(cur);
  const picks = runs.map(
    (r) =>
      `<button type="button" class="rp__pick" data-rp-run="${esc(r.id)}" aria-pressed="${r.id === current}">${badge(r.dataset)}` +
      `<span class="rp__pk"><b>${esc(r.function)}</b><small>${esc(r.slot ? SLOT_NAME[r.slot] : "From history")} · ${esc(r.setup)}</small></span>` +
      `<span class="rp__ps is-${r.status === "kept" ? "ok" : "no"}">${statusWord(r)}</span></button>`,
  );
  const pend = d.pending_runs.map(
    (p) => `<div class="rp__pick is-pending"><span class="rp__pk"><b>${esc(SLOT_NAME[p.slot] ?? p.slot)}</b><small>${esc(p.reason)}</small></span></div>`,
  );
  return picks.concat(pend).join("");
}

export const SVG = {
  restart: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8a4.5 4.5 0 1 0 1.3-3.2M3.5 3v2.3h2.3"/></svg>',
  prev: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 4 6 8l4 4"/></svg>',
  next: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg>',
  play: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3.5v9l7.5-4.5z" fill="currentColor"/></svg>',
  pause: '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5.5 3.5v9M10.5 3.5v9"/></svg>',
};

export function replayShell(d: SiteData, runId: string): string {
  const r = d.runs.find((x) => x.id === runId);
  if (!r) return `<div class="rp ui ui-panel"><p class="rp__empty">${PENDING} No logged run yet.</p></div>`;
  return (
    `<div class="rp ui ui-panel" data-replay data-run="${esc(r.id)}">` +
    `<div class="ui-win__bar"><span class="ui-dots" aria-hidden="true"><i></i><i></i><i></i></span><span class="ui-win__crumb">Nivaran <i>/</i> Replay <i>/</i> <b data-rp-crumb>${esc(r.bug)}</b></span></div>` +
    `<div class="rp__body">` +
    `<div class="rp__side"><p class="rp__label" id="rp-runs">Logged runs</p><div class="rp__picks" role="group" aria-labelledby="rp-runs" data-rp-picker>${picker(d, r.id)}</div></div>` +
    `<div class="rp__main">` +
    `<p class="rp__meta" data-rp-meta>${meta(r)}</p>` +
    `<ol class="rp__steps" aria-label="Steps of this run" data-rp-steps>${stepList(r, 0)}</ol>` +
    `<div class="rp__detail" data-rp-detail tabindex="0" role="region" aria-label="Step detail">${detail(r, r.steps[0])}</div>` +
    `<div class="rp__controls">` +
    `<button type="button" class="rp__btn" data-rp="restart" aria-label="Restart">${SVG.restart}</button>` +
    `<button type="button" class="rp__btn" data-rp="prev" aria-label="Previous step">${SVG.prev}</button>` +
    `<button type="button" class="rp__btn rp__btn--play" data-rp="toggle" aria-label="Play">${SVG.play}</button>` +
    `<button type="button" class="rp__btn" data-rp="next" aria-label="Next step">${SVG.next}</button>` +
    `<span class="rp__count" data-rp-count>1 / ${r.steps.length}</span>` +
    `<label class="rp__speed"><span class="sr-only">Speed</span><select data-rp-speed><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select></label>` +
    `</div><p class="sr-only" aria-live="polite" data-rp-live></p></div></div></div>`
  );
}

/** "When Nivaran can't fix it": every attempt of the no-patch run and why it failed. */
export function noFix(d: SiteData): string {
  const r = d.runs.find((x) => x.slot === "nopatch");
  if (!r) return `<p>${PENDING} No logged run has ended without a patch yet.</p>`;
  const items = r.steps
    .filter((s) => s.kind !== "verdict")
    .map((s) => {
      const l = label(s);
      let why = "";
      if (s.kind === "attempt") {
        why = s.parse_error
          ? `The reply had no patch that applies.`
          : !s.diff
            ? "The model returned no usable patch."
            : `${s.summary?.failed ?? "?"} of ${total(s.summary)} tests still fail${s.output ? `: <code>${esc(s.output.split("\n")[0].slice(0, 140))}</code>` : "."}`;
      } else if (s.kind === "reproduce") why = `${esc(l.note)} on the original code${s.output ? `: <code>${esc(s.output.split("\n")[0].slice(0, 140))}</code>` : "."}`;
      else why = esc(l.note);
      return `<li class="is-${l.tone}"><span class="nf__t">${esc(l.title)}</span><span class="nf__w">${why}</span></li>`;
    });
  return (
    `<div class="nf"><p class="nf__meta">${badge(r.dataset)}<b>${esc(r.bug)}</b> · ${esc(r.function)} · ${esc(r.setup)} · ${tries(r.attempts)} · ${esc(duration(r.seconds))}</p>` +
    `<ol class="nf__list">${items.join("")}</ol>` +
    `<p class="nf__end"><span class="rp__tag is-no">${ICON.no}Nothing kept</span>The code stays as it was. Every attempt and its test output are in the log, so you can take it from there.</p>` +
    `<button type="button" class="btn btn--secondary" data-open-run="${esc(r.id)}">Replay this run</button></div>`
  );
}
