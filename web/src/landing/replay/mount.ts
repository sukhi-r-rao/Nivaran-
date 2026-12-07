// The replay in the browser: drives the machine with a timer and re-renders the parts that
// change. Autoplay only when the visitor allows motion and the replay is on screen.
import type { SiteData } from "../../data/types";
import { atEnd, dwell, initial, reduce, type Action, type ReplayState, type Speed } from "./machine";
import { detail, label, meta, picker, stepList, SVG } from "./view";

export interface ReplayHandle {
  open(runId: string, play?: boolean): void;
  state(): ReplayState;
}

export function mountReplay(root: HTMLElement, data: SiteData): ReplayHandle {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = <T extends HTMLElement>(sel: string) => root.querySelector<T>(sel)!;
  const steps = $("[data-rp-steps]");
  const det = $("[data-rp-detail]");
  const live = $("[data-rp-live]");
  const play = $<HTMLButtonElement>('[data-rp="toggle"]');
  const count = $("[data-rp-count]");
  const speedSel = $<HTMLSelectElement>("[data-rp-speed]");
  const pick = $("[data-rp-picker]");

  const runOf = (id: string) => data.runs.find((r) => r.id === id)!;
  let run = runOf(root.dataset.run!);
  let s: ReplayState = initial(run.id, run.steps.length, false);
  let visible = false;
  let timer = 0;
  let shownIndex = -1;
  let shownRun = run.id;
  let touched = false; // the visitor has used the controls, so autoplay stays out of the way

  const render = (announce: boolean) => {
    if (shownRun !== s.run) {
      run = runOf(s.run);
      root.dataset.run = run.id;
      $("[data-rp-crumb]").textContent = run.bug;
      $("[data-rp-meta]").innerHTML = meta(run);
      pick.innerHTML = picker(data, run.id);
      shownRun = run.id;
      shownIndex = -1;
    }
    if (shownIndex !== s.index) {
      steps.innerHTML = stepList(run, s.index);
      det.innerHTML = detail(run, run.steps[s.index]);
      det.scrollTop = 0;
      const cur = steps.querySelector<HTMLElement>('[aria-current="step"]');
      // keep the current step in view inside the list, never scrolling the page itself
      if (cur) steps.scrollTo({ left: cur.offsetLeft - (steps.clientWidth - cur.offsetWidth) / 2, top: cur.offsetTop - (steps.clientHeight - cur.offsetHeight) / 2 });
      shownIndex = s.index;
      const l = label(run.steps[s.index]);
      if (announce) live.textContent = `Step ${s.index + 1} of ${s.count}: ${l.title}, ${l.note}.`;
    }
    count.textContent = `${s.index + 1} / ${s.count}`;
    play.innerHTML = s.playing ? SVG.pause : SVG.play;
    play.setAttribute("aria-label", s.playing ? "Pause" : atEnd(s) ? "Play again" : "Play");
    root.classList.toggle("is-playing", s.playing);
  };

  const schedule = () => {
    clearTimeout(timer);
    if (!s.playing || !visible) return;
    timer = window.setTimeout(() => dispatch({ type: "tick" }), dwell(run.steps[s.index].kind, s.speed));
  };

  const dispatch = (a: Action, announce = a.type !== "tick") => {
    if (announce) touched = true;
    s = reduce(s, a);
    render(announce || !s.playing);
    schedule();
  };

  root.addEventListener("click", (e) => {
    const t = (e.target as HTMLElement).closest<HTMLElement>("[data-rp], [data-rp-seek], [data-rp-run]");
    if (!t) return;
    if (t.dataset.rp) dispatch({ type: t.dataset.rp as "toggle" | "prev" | "next" | "restart" });
    else if (t.dataset.rpSeek) dispatch({ type: "seek", index: Number(t.dataset.rpSeek) });
    else if (t.dataset.rpRun) dispatch({ type: "load", run: t.dataset.rpRun, count: runOf(t.dataset.rpRun).steps.length, play: !reduced });
  });
  // arrow keys move through the steps when the step list has focus
  steps.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    dispatch({ type: e.key === "ArrowRight" || e.key === "ArrowDown" ? "next" : "prev" });
    steps.querySelector<HTMLElement>('[aria-current="step"]')?.focus();
  });
  speedSel.addEventListener("change", () => dispatch({ type: "speed", speed: Number(speedSel.value) as Speed }));

  new IntersectionObserver(([e]) => {
    visible = e.isIntersecting;
    schedule();
  }).observe(root);

  // with motion allowed the first run plays by itself once the replay is on screen, starting a
  // moment after the page has loaded so it never competes with the first paint
  render(false);
  if (!reduced) {
    const start = () => setTimeout(() => !touched && dispatch({ type: "play" }, false), 1200);
    if (document.readyState === "complete") start();
    else addEventListener("load", start, { once: true });
  }

  return {
    open(runId: string, playIt = !reduced) {
      dispatch({ type: "load", run: runId, count: runOf(runId).steps.length, play: playIt });
    },
    state: () => s,
  };
}
