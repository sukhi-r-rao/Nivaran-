// Everything the build needs to fill index.html: the base blocks plus the replay's.
import { registerBlock, renderPage, slot } from "./render";
import { noFix, replayShell } from "./replay/view";

export const defaultRun = (d: Parameters<typeof renderPage>[1]) => (slot(d, "gcd") ?? d.runs[0])?.id ?? "";

registerBlock("replay", (d) => replayShell(d, defaultRun(d)));
registerBlock("no-fix", noFix);

export { renderPage };
