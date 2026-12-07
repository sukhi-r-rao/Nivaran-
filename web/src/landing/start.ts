// Quick start (OS tabs, copyable commands, expected output) and the citation block.
import type { SiteData } from "../data/types";
import { esc, PENDING } from "./html";
import { mountTabs } from "./tabs";

export const README = (d: SiteData) => `${d.repo.url}#readme`;
export const README_PAPER = (d: SiteData) => `${d.repo.url}#notes-for-the-paper`;
/** The paper's URL, or the README's notes for the paper until it is published (TODO). */
export const paperHref = (d: SiteData) => d.paper.url ?? README_PAPER(d);

interface Block {
  title: string;
  code: string;
  out?: string;
}

function steps(d: SiteData, os: "win" | "nix"): Block[] {
  const py = os === "win" ? "python" : "python3";
  const act = os === "win" ? ".\\.venv\\Scripts\\Activate.ps1" : "source .venv/bin/activate";
  const install = os === "win" ? "winget install Ollama.Ollama" : "curl -fsSL https://ollama.com/install.sh | sh   # macOS: brew install ollama";
  return [
    {
      title: "Clone and install",
      code: [`git clone ${d.repo.url}.git nivaran`, "cd nivaran", `${py} -m venv .venv`, act, "pip install -r requirements.txt"].join("\n"),
    },
    {
      title: "Pull the two models",
      code: [install, `ollama pull ${d.project.local_model}`, `ollama pull ${d.project.embed_model}`].join("\n"),
    },
    {
      title: "Fetch a benchmark",
      code: `${py} scripts/fetch_quixbugs.py`,
    },
    {
      title: "Run the web app",
      code: [
        "# Node 20+ builds the site once",
        os === "win" ? "cd web; npm install; npm run build; cd .." : "(cd web && npm install && npm run build)",
        `${py} -m nivaran.server`,
      ].join("\n"),
      out: "Nivaran on http://127.0.0.1:8765",
    },
    {
      title: "Or run the Streamlit app",
      code: "streamlit run app/streamlit_app.py",
      out: "You can now view your Streamlit app in your browser.\n\n  Local URL: http://localhost:8501",
    },
  ];
}

const COPY_ICON = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M3 10.5V3.5A1 1 0 0 1 4 2.5h6.5"/></svg>';

export function codeBlock(code: string, label: string): string {
  return (
    `<div class="qs__code"><pre tabindex="0" aria-label="${esc(label)}"><code>${esc(code)}</code></pre>` +
    `<button type="button" class="qs__copy" data-copy aria-label="Copy: ${esc(label)}">${COPY_ICON}<span>Copy</span></button></div>`
  );
}

function panel(d: SiteData, os: "win" | "nix", open: boolean): string {
  const items = steps(d, os).map(
    (b, i) =>
      `<li><h3><span>${String(i + 1).padStart(2, "0")}</span>${esc(b.title)}</h3>${codeBlock(b.code, b.title)}` +
      (b.out ? `<p class="qs__h">Expected output</p><pre class="qs__out" tabindex="0" aria-label="Expected output: ${esc(b.title)}"><code>${esc(b.out)}</code></pre>` : "") +
      `</li>`,
  );
  return `<div class="qs__panel" role="tabpanel" id="qs-${os}" aria-labelledby="qs-tab-${os}"${open ? "" : " hidden"}><ol class="qs__steps">${items.join("")}</ol></div>`;
}

export function renderQuickstart(d: SiteData): string {
  return (
    `<div class="qs" data-quickstart>` +
    `<div class="rc__tabs" role="tablist" aria-label="Operating system">` +
    `<button class="rc__tab" role="tab" type="button" id="qs-tab-win" aria-controls="qs-win" aria-selected="true" tabindex="0">Windows PowerShell</button>` +
    `<button class="rc__tab" role="tab" type="button" id="qs-tab-nix" aria-controls="qs-nix" aria-selected="false" tabindex="-1">Linux and macOS</button></div>` +
    panel(d, "win", true) +
    panel(d, "nix", false) +
    `</div>`
  );
}

export function bibtex(d: SiteData): string {
  const year = d.generated.slice(0, 4);
  const authors = d.project.authors.length ? d.project.authors.join(" and ") : "TODO";
  const sw = [
    `@software{nivaran${year},`,
    `  author  = {${authors}},`,
    `  title   = {Nivaran: ${d.project.description ?? ""}},`,
    `  year    = {${year}},`,
    `  version = {${d.project.version ?? ""}},`,
    `  license = {${d.project.license ?? ""}},`,
    `  url     = {${d.repo.url}}`,
    `}`,
  ];
  return sw.join("\n");
}

export function renderCite(d: SiteData): string {
  const paper = d.paper.url
    ? `<a class="link" href="${esc(d.paper.url)}">${esc(d.paper.title ?? "Read the paper")}</a>`
    : `${PENDING} The paper is not out yet; until it is, cite the software.`;
  return (
    `<dl class="cite__facts"><div><dt>Authors</dt><dd>${esc(d.project.authors.join(", ")) || PENDING}</dd></div>` +
    `<div><dt>Paper</dt><dd>${paper}</dd></div>` +
    `<div><dt>Version</dt><dd>${esc(d.project.version)} · ${esc(d.project.license)} licence</dd></div></dl>` +
    codeBlock(bibtex(d), "BibTeX")
  );
}

export function mountStart(root: Document | HTMLElement = document) {
  for (const q of root.querySelectorAll<HTMLElement>("[data-quickstart] [role='tablist']")) mountTabs(q);
  for (const b of root.querySelectorAll<HTMLButtonElement>("[data-copy]")) {
    b.addEventListener("click", async () => {
      const text = b.parentElement!.querySelector("code")!.textContent ?? "";
      const label = b.querySelector("span")!;
      try {
        await navigator.clipboard.writeText(text);
        label.textContent = "Copied";
      } catch {
        // no clipboard permission: select the text so Ctrl+C works
        const range = document.createRange();
        range.selectNodeContents(b.parentElement!.querySelector("code")!);
        getSelection()?.removeAllRanges();
        getSelection()?.addRange(range);
        label.textContent = "Selected";
      }
      setTimeout(() => (label.textContent = "Copy"), 1800);
    });
  }
}
