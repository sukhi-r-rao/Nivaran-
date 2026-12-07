// The "four steps" picture: a flat drawing of one real repair (the gcd run). The failing tests, the
// functions ranked top to bottom with the culprit in red, the changed line and the suite passing.
// It steps through the four stages beside the step list; with reduced motion it shows them all.
import type { SiteData } from "../data/types";
import { esc, PENDING } from "./html";
import { parseDiff, slot, stepOf, stepsOf, total } from "./render";

const STAGE_MS = 3200;

export function renderSteps(d: SiteData): string {
  const run = slot(d, "gcd");
  if (!run) return `<div class="fs fs--empty">${PENDING}</div>`;
  const repro = stepOf(run, "reproduce");
  const rank = stepOf(run, "rank");
  const last = stepsOf(run, "attempt").at(-1);
  const verdict = stepOf(run, "verdict");
  const failed = repro?.summary?.failed ?? 0;
  const n = total(repro?.summary);
  const suspects = (rank?.suspects ?? []).slice(0, 5);
  const top = Math.max(...suspects.map((s) => s.score), 1e-9);
  const lines = parseDiff(verdict?.diff ?? "").hunks.flatMap((h) => h.lines).filter((l) => l.type !== "ctx");
  const passed = last?.summary?.passed ?? 0;
  const after = total(last?.summary);

  const box = (ok: boolean) => `<i class="${ok ? "is-ok" : "is-bad"}"></i>`;
  const stage = (i: number, label: string, body: string) =>
    `<div class="fs__stage" data-at="${i}"><p class="fs__label"><span>0${i + 1}</span>${label}</p>${body}</div>`;

  return (
    `<figure class="fs" data-flat-steps data-step="3" aria-label="${esc(`The ${run.bug} repair in four steps: ${failed} of ${n} tests fail; ${suspects.length} functions ranked with ${suspects[0]?.name ?? "the culprit"} first; one line rewritten; ${passed} of ${after} tests pass and the patch is kept`)}">` +
    `<div class="fs__bar"><span class="fs__title">${esc(run.bug)}</span><span class="fs__now" data-fs-now aria-hidden="true"></span>` +
    `<button type="button" class="fs__pause" data-fs-pause aria-pressed="false">Pause</button></div>` +
    `<div class="fs__body" aria-hidden="true">` +
    stage(0, `pytest: ${failed} of ${n} tests fail`, `<div class="fs__tests">${Array.from({ length: n }, (_, i) => box(i >= failed)).join("")}</div>`) +
    stage(
      1,
      "Functions ranked",
      `<ol class="fs__rank">${suspects
        .map(
          (s) =>
            `<li class="${s.culprit ? "is-culprit" : ""}"><code>${esc(s.name ?? s.file ?? "")}()</code>` +
            `<span class="fs__score" style="--w:${Math.round((s.score / top) * 100)}%"></span></li>`,
        )
        .join("")}</ol>`,
    ) +
    stage(
      2,
      "One function rewritten",
      `<pre class="fs__diff">${lines.map((l) => `<span class="${l.type === "del" ? "is-del" : "is-add"}">${l.type === "del" ? "-" : "+"} ${esc(l.text.trim())}</span>`).join("")}</pre>`,
    ) +
    stage(3, `pytest: ${passed} of ${after} pass, patch kept`, `<div class="fs__tests">${Array.from({ length: after }, (_, i) => box(i < passed)).join("")}</div>`) +
    `</div></figure>`
  );
}

export function mountSteps(root: Document = document) {
  const fig = root.querySelector<HTMLElement>("[data-flat-steps]");
  if (!fig) return;
  const items = [...root.querySelectorAll<HTMLLIElement>("[data-steps-list] li")];
  const btn = fig.querySelector<HTMLButtonElement>("[data-fs-pause]")!;
  const now = fig.querySelector<HTMLElement>("[data-fs-now]")!;
  const show = (i: number) => {
    fig.dataset.step = String(i);
    items.forEach((li, j) => li.classList.toggle("is-current", j === i));
    now.textContent = `Step ${i + 1} of 4`;
  };
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    // everything at once, nothing moves
    fig.classList.add("is-still");
    btn.hidden = true;
    items.forEach((li) => li.classList.remove("is-current"));
    return;
  }
  let step = 0;
  let paused = false;
  let visible = false;
  let timer = 0;
  const run = () => {
    clearInterval(timer);
    if (paused || !visible) return;
    timer = window.setInterval(() => show((step = (step + 1) % 4)), STAGE_MS);
  };
  show(step);
  btn.addEventListener("click", () => {
    paused = !paused;
    btn.setAttribute("aria-pressed", String(paused));
    btn.textContent = paused ? "Play" : "Pause";
    run();
  });
  new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    run();
  }).observe(fig);
}
