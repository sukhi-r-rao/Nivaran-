// Light or dark: the system's setting until the visitor picks one with the toggle, then theirs.
const KEY = "nivaran-theme";
type Theme = "light" | "dark";

export function mountTheme(root: Document = document) {
  const html = root.documentElement;
  const sys = matchMedia("(prefers-color-scheme: dark)");
  const buttons = [...root.querySelectorAll<HTMLButtonElement>("[data-theme-toggle]")];
  const stored = (): Theme | null => {
    try {
      const t = localStorage.getItem(KEY);
      return t === "dark" || t === "light" ? t : null;
    } catch {
      return null;
    }
  };
  const apply = (t: Theme) => {
    html.dataset.theme = t;
    html.dataset.mode = t; // the kit's grounds read light or dark from here
    for (const b of buttons) {
      b.setAttribute("aria-pressed", String(t === "dark"));
      b.setAttribute("aria-label", "Dark theme");
    }
  };
  apply(stored() ?? (sys.matches ? "dark" : "light"));
  sys.addEventListener("change", (e) => {
    if (!stored()) apply(e.matches ? "dark" : "light");
  });
  for (const b of buttons)
    b.addEventListener("click", () => {
      const t: Theme = html.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(KEY, t);
      } catch {
        /* private mode: the choice lasts for this page only */
      }
      apply(t);
    });
}
