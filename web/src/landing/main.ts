// The landing page's own behaviour. The HTML is already filled from site.json at build time;
// this adds what needs the browser: the results tabs and tooltips, and the replay.
import site from "../data/site.json";
import type { SiteData } from "../data/types";
import { mountResults } from "./results";
import { mountReplay } from "./replay/mount";
import { mountStart } from "./start";

const data = site as unknown as SiteData;

for (const el of document.querySelectorAll<HTMLElement>("[data-results]")) mountResults(el);
mountStart();

const rp = document.querySelector<HTMLElement>("[data-replay]");
if (rp) {
  const replay = mountReplay(rp, data);
  // a history row or a "Replay this run" button opens that run in the replay above
  const open = (id: string) => {
    replay.open(id);
    rp.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
    rp.querySelector<HTMLElement>('[aria-current="step"]')?.focus({ preventScroll: true });
  };
  for (const el of document.querySelectorAll<HTMLElement>("[data-run]:not([data-replay]), [data-open-run]")) {
    const id = el.dataset.openRun ?? el.dataset.run!;
    if (el.tagName === "LI") {
      el.tabIndex = 0;
      el.setAttribute("role", "button");
      el.setAttribute("aria-label", `Replay ${data.runs.find((r) => r.id === id)?.bug ?? id}`);
    }
    el.addEventListener("click", () => open(id));
    el.addEventListener("keydown", (e) => {
      if (el.tagName === "LI" && (e.key === "Enter" || e.key === " ")) {
        e.preventDefault();
        open(id);
      }
    });
  }
}
