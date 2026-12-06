"""Look of the app: one stylesheet (works in the light and the dark theme) + HTML helpers.

Colours come from Streamlit's theme (`.streamlit/config.toml`); the CSS below only uses
the theme's text colour with transparency for borders and muted text, plus two accents,
so the same rules read well in both themes.
"""

from __future__ import annotations

import html

import streamlit as st

GREEN, BLUE, RED, ORANGE = "#2ea043", "#3b82f6", "#e5534b", "#d29922"

CSS = f"""
<style>
:root {{ --nv-line: color-mix(in srgb, currentColor 16%, transparent);
         --nv-muted: color-mix(in srgb, currentColor 62%, transparent);
         --nv-green: {GREEN}; --nv-blue: {BLUE}; --nv-red: {RED}; --nv-orange: {ORANGE}; }}
.block-container {{ padding-top: 2rem; max-width: 1180px; }}
.nv-hero {{ border: 1px solid var(--nv-line); border-radius: 14px;
  padding: clamp(1.2rem, 3vw, 2.3rem); margin-bottom: .6rem;
  background: radial-gradient(900px 260px at 0% -10%,
                color-mix(in srgb, var(--nv-green) 16%, transparent), transparent 60%),
              radial-gradient(700px 260px at 100% 0%,
                color-mix(in srgb, var(--nv-blue) 12%, transparent), transparent 60%); }}
.nv-eyebrow {{ display: inline-block; font-size: .75rem; color: var(--nv-green);
  border: 1px solid color-mix(in srgb, var(--nv-green) 45%, transparent);
  border-radius: 999px; padding: 2px 10px; margin-bottom: .8rem; }}
.nv-h1 {{ font-size: clamp(2rem, 4.6vw, 3.1rem); line-height: 1.06; font-weight: 800;
  letter-spacing: -.03em; margin: 0 0 .6rem; }}
.nv-h1 span {{ background: linear-gradient(90deg, var(--nv-green), var(--nv-blue));
  -webkit-background-clip: text; background-clip: text; color: transparent; }}
.nv-sub {{ font-size: 1.1rem; margin: .2rem 0; }}
.nv-muted {{ color: var(--nv-muted); }}
.nv-term {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: .84rem;
  white-space: pre; overflow-x: auto; border: 1px solid var(--nv-line); border-radius: 10px;
  padding: .85rem 1rem; margin-top: 1.1rem;
  background: color-mix(in srgb, currentColor 5%, transparent); }}
.nv-term .add {{ color: var(--nv-green); }} .nv-term .del {{ color: var(--nv-red); }}
.nv-term .ok {{ color: var(--nv-green); font-weight: 700; }}
.nv-label {{ font-size: .74rem; letter-spacing: .12em; text-transform: uppercase;
  color: var(--nv-muted); margin: 1.6rem 0 .6rem; }}
.nv-grid {{ display: grid; gap: .8rem; }}
.nv-g5 {{ grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }}
.nv-g4 {{ grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); }}
.nv-g2 {{ grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }}
.nv-card {{ border: 1px solid var(--nv-line); border-radius: 12px; padding: 1rem 1.1rem;
  background: color-mix(in srgb, currentColor 3%, transparent); }}
.nv-card h4 {{ margin: .25rem 0 .35rem; font-size: 1.02rem; }}
.nv-card p {{ margin: 0; color: var(--nv-muted); font-size: .9rem; }}
.nv-num {{ color: var(--nv-green); font-size: .75rem; font-weight: 700; }}
.nv-stat .v {{ font-size: 1.7rem; font-weight: 800; line-height: 1.2; }}
.nv-stat .l {{ color: var(--nv-muted); font-size: .8rem; }}
.nv-stat .h {{ font-size: .74rem; margin-top: .3rem; color: var(--nv-muted); }}
.nv-bar {{ height: 8px; border: 1px solid var(--nv-line); border-radius: 99px;
  overflow: hidden; margin-top: .6rem; }}
.nv-bar i {{ display: block; height: 100%; background: var(--nv-green); }}
.nv-pill {{ display: inline-block; font-size: .74rem; padding: 1px 9px; border-radius: 999px;
  border: 1px solid var(--nv-line); margin: .45rem .3rem 0 0; color: var(--nv-muted); }}
.nv-pill.g {{ color: var(--nv-green);
  border-color: color-mix(in srgb, var(--nv-green) 50%, transparent); }}
.nv-pill.b {{ color: var(--nv-blue);
  border-color: color-mix(in srgb, var(--nv-blue) 50%, transparent); }}
.nv-badge {{ display: inline-block; font-size: .76rem; font-weight: 700; padding: 0 9px;
  border-radius: 999px; border: 1px solid; }}
.nv-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%;
  margin-right: .4rem; vertical-align: middle; }}
.nv-status {{ font-size: .8rem; line-height: 1.7; }}
.nv-foot {{ color: var(--nv-muted); font-size: .78rem; border-top: 1px solid var(--nv-line);
  margin-top: 2.2rem; padding-top: .9rem; }}
@media (max-width: 640px) {{ .nv-term {{ font-size: .74rem; }} }}
</style>
"""

STATUS_COLORS = {"pass": GREEN, "done": GREEN, "fail": RED, "failed": RED, "error": "#6b7280",
                 "timeout": ORANGE, "running": BLUE, "queued": "#6b7280",
                 "interrupted": ORANGE, "cancelled": "#6b7280"}


def apply() -> None:
    """Inject the stylesheet (call once per run, from the router)."""
    st.html(CSS)


def esc(text: object) -> str:
    return html.escape(str(text))


def badge(status: str | None, text: str | None = None) -> str:
    """Pill-shaped status badge (HTML)."""
    color = STATUS_COLORS.get(status or "error", "#6b7280")
    return (f"<span class='nv-badge' style='color:{color};border-color:{color};"
            f"background:color-mix(in srgb,{color} 12%,transparent)'>"
            f"{esc(text or status or 'no test')}</span>")


def dot(ok: bool | None) -> str:
    color = GREEN if ok else (ORANGE if ok is None else RED)
    return f"<span class='nv-dot' style='background:{color}'></span>"


def card(title: str, body: str, num: str = "", pills: list[tuple[str, str]] = ()) -> str:
    """A bordered card; pills are (text, class) pairs, class in {'', 'g', 'b'}."""
    p = "".join(f"<span class='nv-pill {c}'>{esc(t)}</span>" for t, c in pills)
    n = f"<div class='nv-num'>{esc(num)}</div>" if num else ""
    return f"<div class='nv-card'>{n}<h4>{title}</h4><p>{body}</p>{p}</div>"


def stat(value: object, label: str, hint: str = "", bar: float | None = None) -> str:
    """A number tile with an optional hint line and progress bar (0..1)."""
    b = (f"<div class='nv-bar'><i style='width:{max(0.0, min(bar, 1.0)) * 100:.0f}%'></i>"
         "</div>") if bar is not None else ""
    h = f"<div class='h'>{hint}</div>" if hint else ""
    return f"<div class='nv-card nv-stat'><div class='v'>{esc(value)}</div>" \
           f"<div class='l'>{esc(label)}</div>{h}{b}</div>"


def grid(items: list[str], cols: str = "g4") -> str:
    return f"<div class='nv-grid nv-{cols}'>{''.join(items)}</div>"


def label(text: str) -> None:
    st.html(f"<div class='nv-label'>{esc(text)}</div>")
