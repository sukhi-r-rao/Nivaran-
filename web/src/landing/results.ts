// The results chart: plausible vs correct fix rate per setup, one panel per dataset.
// renderResults() builds it at build time (see render.ts); mountResults() adds the tabs'
// keyboard handling and the bar tooltips in the browser.
import type { DatasetId, McNemarRow, SetupResult, SiteData } from "../data/types";
import { esc, PENDING } from "./html";

const pct = (x: number) => `${Math.round(x * 100)}%`;
const ORDER: DatasetId[] = ["quixbugs", "planted", "bugsinpy"];

/** What a setup's slot says when it has no bar. */
export function slotNote(r: SetupResult): string | null {
  switch (r.status) {
    case "not-applicable":
      return "not run on this set";
    case "not-run":
      return "not run yet";
    case "running":
      return `running, ${r.n} of ${r.total ?? "?"}`;
    default:
      return r.plausible_rate === null ? "too few bugs" : null;
  }
}

export function describe(id: string, r: SetupResult): string {
  const note = slotNote(r);
  if (note || r.status !== "done") return `${id}: ${note}`;
  const corr = r.correct_rate === null ? "correct: review pending" : `correct ${pct(r.correct_rate)} (${r.correct} of ${r.n})`;
  return `${id}: plausible ${pct(r.plausible_rate!)} (${r.plausible} of ${r.n}), ${corr}`;
}

/** The dataset shown first: the one with the most finished setups. */
export function defaultDataset(d: SiteData): DatasetId {
  const done = (ds: DatasetId) => Object.values(d.results[ds]).filter((r) => r.status === "done").length;
  return [...ORDER].sort((a, b) => done(b) - done(a))[0];
}

function bars(d: SiteData, ds: DatasetId): string {
  const cols = d.setups.map((id) => {
    const r = d.results[ds][id];
    const note = slotNote(r);
    const label = esc(describe(id, r));
    if (note || r.status !== "done") {
      return `<div class="rc__col is-empty" tabindex="0" aria-label="${label}" data-tip="${label}"><div class="rc__plot"><span class="rc__note">${esc(note)}</span></div><span class="rc__x">${id}</span></div>`;
    }
    const p = r.plausible_rate!;
    const c = r.correct_rate;
    return (
      `<div class="rc__col" tabindex="0" aria-label="${label}" data-tip="${label}"><div class="rc__plot">` +
      `<span class="rc__bar rc__bar--p" style="--v:${p}"><b class="rc__val">${pct(p)}</b></span>` +
      (c === null
        ? `<span class="rc__bar rc__bar--c is-pending" style="--v:0"><b class="rc__val">?</b></span>`
        : `<span class="rc__bar rc__bar--c" style="--v:${c}"><b class="rc__val">${pct(c)}</b></span>`) +
      `</div><span class="rc__x">${id}</span></div>`
    );
  });
  return (
    `<div class="rc__chart" role="group" aria-label="Fix rate per setup on ${esc(d.datasets[ds].label)}">` +
    `<div class="rc__axis" aria-hidden="true"><span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0</span></div>` +
    `<div class="rc__grid" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span></div>` +
    `<div class="rc__cols">${cols.join("")}</div></div>`
  );
}

function cell(v: number | null | undefined, n?: number | null, of?: number | null): string {
  if (v === null || v === undefined) return PENDING;
  return n === undefined ? pct(v) : `${pct(v)} <span class="muted">(${n} of ${of})</span>`;
}

function table(d: SiteData, ds: DatasetId): string {
  const recall = ds !== "quixbugs";
  const rows = d.setups.map((id) => {
    const r = d.results[ds][id];
    if (r.status !== "done") return `<tr><th scope="row">${id}</th><td colspan="${recall ? 4 : 2}">${esc(slotNote(r))}</td></tr>`;
    return (
      `<tr><th scope="row">${id}</th><td>${cell(r.plausible_rate, r.plausible, r.n)}</td><td>${cell(r.correct_rate, r.correct, r.n)}</td>` +
      (recall ? `<td>${r.recall1 === null ? "–" : pct(r.recall1)}</td><td>${r.recall5 === null ? "–" : pct(r.recall5)}</td>` : "") +
      `</tr>`
    );
  });
  return (
    `<details class="rc__table"><summary>Exact values</summary><div class="rc__scroll"><table><caption class="sr-only">Fix rates on ${esc(d.datasets[ds].label)}</caption>` +
    `<thead><tr><th scope="col">Setup</th><th scope="col">Plausible</th><th scope="col">Correct</th>${recall ? '<th scope="col">Recall@1</th><th scope="col">Recall@5</th>' : ""}</tr></thead>` +
    `<tbody>${rows.join("")}</tbody></table></div></details>`
  );
}

export function mcnemarLine(row: McNemarRow, label: string): string {
  const sig = row.p < 0.05 ? "a significant difference" : "no significant difference";
  return (
    `${row.a} vs ${row.b} on ${esc(label)} (${row.outcome} fixes, ${row.n} bugs): ` +
    `${row.a_only} fixed only by ${row.a}, ${row.b_only} only by ${row.b}; McNemar p = ${row.p.toFixed(2)}, ${sig}.`
  );
}

function panel(d: SiteData, ds: DatasetId, open: boolean): string {
  const mc = d.mcnemar[ds];
  const notes =
    mc.length > 0
      ? mc.map((m) => `<li>${mcnemarLine(m, d.datasets[ds].label)}</li>`).join("")
      : `<li>McNemar comparisons appear once two neighbouring setups have finished on ${esc(d.datasets[ds].label)}.</li>`;
  return (
    `<div class="rc__panel" role="tabpanel" id="rc-${ds}" aria-labelledby="rc-tab-${ds}"${open ? "" : " hidden"}>` +
    bars(d, ds) +
    table(d, ds) +
    `<ul class="rc__foot">${notes}</ul></div>`
  );
}

export function renderResults(d: SiteData): string {
  const first = defaultDataset(d);
  const tabs = ORDER.map(
    (ds) =>
      `<button class="rc__tab" role="tab" type="button" id="rc-tab-${ds}" aria-controls="rc-${ds}" aria-selected="${ds === first}" tabindex="${ds === first ? 0 : -1}">${esc(d.datasets[ds].label)}</button>`,
  ).join("");
  return (
    `<div class="rc" data-results>` +
    `<div class="rc__top"><div class="rc__tabs" role="tablist" aria-label="Dataset">${tabs}</div>` +
    `<ul class="rc__legend"><li><i class="rc__key rc__key--p"></i>Plausible: every test passes</li>` +
    `<li><i class="rc__key rc__key--c"></i>Correct: a person read the patch${d.reviewed ? "" : " (review pending)"}</li></ul></div>` +
    ORDER.map((ds) => panel(d, ds, ds === first)).join("") +
    `<div class="rc__tip" aria-hidden="true" hidden></div></div>`
  );
}

/** Tabs (arrow keys, Home, End) and bar tooltips on hover or focus. */
export function mountResults(root: HTMLElement) {
  const tabs = [...root.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
  const select = (t: HTMLButtonElement, focus = true) => {
    for (const x of tabs) {
      const on = x === t;
      x.setAttribute("aria-selected", String(on));
      x.tabIndex = on ? 0 : -1;
      root.querySelector<HTMLElement>(`#${x.getAttribute("aria-controls")}`)!.hidden = !on;
    }
    if (focus) t.focus();
  };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => select(t, false));
    t.addEventListener("keydown", (e) => {
      const k = e.key;
      const j = k === "ArrowRight" ? (i + 1) % tabs.length : k === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length : k === "Home" ? 0 : k === "End" ? tabs.length - 1 : -1;
      if (j >= 0) {
        e.preventDefault();
        select(tabs[j]);
      }
    });
  });
  const tip = root.querySelector<HTMLElement>(".rc__tip")!;
  const show = (col: HTMLElement) => {
    tip.textContent = col.dataset.tip ?? "";
    tip.hidden = false;
    const r = col.getBoundingClientRect();
    const host = root.getBoundingClientRect();
    const x = Math.min(Math.max(8, r.left - host.left + r.width / 2 - 120), host.width - 248);
    tip.style.left = `${x}px`;
    tip.style.top = `${r.top - host.top - 8}px`;
  };
  const hide = () => (tip.hidden = true);
  root.querySelectorAll<HTMLElement>(".rc__col").forEach((col) => {
    col.addEventListener("pointerenter", () => show(col));
    col.addEventListener("pointerleave", hide);
    col.addEventListener("focus", () => show(col));
    col.addEventListener("blur", hide);
  });
}
