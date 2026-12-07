// Everything the build needs to fill index.html: the base blocks plus the replay's, the quick
// start's and the citation's.
import { esc } from "./html";
import { registerBlock, renderPage, slot } from "./render";
import { noFix, replayShell } from "./replay/view";
import { paperHref, renderCite, renderQuickstart } from "./start";
import { renderSteps } from "./steps";

export const defaultRun = (d: Parameters<typeof renderPage>[1]) => (slot(d, "gcd") ?? d.runs[0])?.id ?? "";

registerBlock("replay", (d) => replayShell(d, defaultRun(d)));
registerBlock("no-fix", noFix);
registerBlock("quickstart", renderQuickstart);
registerBlock("cite", renderCite);
registerBlock("steps-art", renderSteps);
registerBlock("paper-href", (d) => esc(paperHref(d)));
registerBlock("repo-href", (d) => esc(d.repo.url));

export { renderPage };

// Absolute addresses for crawlers once the site's URL is known (SITE_URL in build_site_data.py).
const abs = (d: Parameters<typeof renderPage>[1], path: string) => (d.site.url ? new URL(path, d.site.url).href : path);
registerBlock("og-image", (d) => esc(abs(d, "/og.png")));
registerBlock("head-urls", (d) =>
  d.site.url ? `<link rel="canonical" href="${esc(abs(d, "/"))}">\n<meta property="og:url" content="${esc(abs(d, "/"))}">` : "<!-- canonical and og:url: set SITE_URL in scripts/build_site_data.py -->",
);
