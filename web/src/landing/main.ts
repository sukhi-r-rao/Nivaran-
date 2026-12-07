// The landing page's own behaviour. The HTML is already filled from site.json at build time;
// this adds what needs the browser: the results tabs and tooltips (and, later, the replay).
import { mountResults } from "./results";

for (const el of document.querySelectorAll<HTMLElement>("[data-results]")) mountResults(el);
