// WAI-ARIA tabs: click, arrow keys, Home and End. Each tab's aria-controls names its panel.
export function mountTabs(list: HTMLElement, onSelect?: (tab: HTMLButtonElement) => void) {
  const tabs = [...list.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
  const select = (t: HTMLButtonElement, focus: boolean) => {
    for (const x of tabs) {
      const on = x === t;
      x.setAttribute("aria-selected", String(on));
      x.tabIndex = on ? 0 : -1;
      const panel = document.getElementById(x.getAttribute("aria-controls")!);
      if (panel) panel.hidden = !on;
    }
    if (focus) t.focus();
    onSelect?.(t);
  };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => select(t, false));
    t.addEventListener("keydown", (e) => {
      const n = tabs.length;
      const j = { ArrowRight: (i + 1) % n, ArrowLeft: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
      if (j !== undefined) {
        e.preventDefault();
        select(tabs[j], true);
      }
    });
  });
  return { select: (i: number) => select(tabs[i], false) };
}
