// Everything the build needs to fill index.html: the base blocks plus the replay's, the quick
// start's and the citation's.
import { esc } from "./html";
import { registerBlock, renderPage, slot } from "./render";
import { noFix, replayShell } from "./replay/view";
import { paperHref, renderCite, renderQuickstart } from "./start";

export const defaultRun = (d: Parameters<typeof renderPage>[1]) => (slot(d, "gcd") ?? d.runs[0])?.id ?? "";

registerBlock("replay", (d) => replayShell(d, defaultRun(d)));
registerBlock("no-fix", noFix);
registerBlock("quickstart", renderQuickstart);
registerBlock("cite", renderCite);
registerBlock("paper-href", (d) => esc(paperHref(d)));
registerBlock("repo-href", (d) => esc(d.repo.url));

export { renderPage };
