# Nivaran web

The public landing page and the web app for Nivaran, in one Vite + React + TypeScript project.

- `/` is the landing page: a 3D "code constellation" (three.js through React Three Fiber),
  a scroll-pinned walk through the repair, and the facts about the project.
- `/app` is the live app: run a repair on a benchmark bug or an uploaded project, watch every
  step stream in, browse the history, the experiment results and the system status. It talks to
  `python -m nivaran.server` (see `nivaran/server.py`).

## Run it

```bash
# 1. the API (from the repository root; Streamlit's extra brings Starlette and uvicorn)
pip install -e .[app]
python -m nivaran.server            # http://127.0.0.1:8765

# 2a. development, with hot reload (Vite forwards /api to port 8765)
cd web
npm install
npm run dev                         # http://localhost:5173

# 2b. or build once and let the API server serve the site too
npm run build                       # writes web/dist/
# then open http://127.0.0.1:8765 (landing) and http://127.0.0.1:8765/app
```

The server only listens on localhost unless `NIVARAN_APP_PASSWORD` is set; with it, the app
asks for the password and sends it as a bearer token. The API key (`NIVARAN_API_KEY`) never
leaves the server.

## Palette and type

| Token | Hex | Used for |
|---|---|---|
| Warm Ivory | `#F5F1E9` | main background, clean sections |
| Obsidian | `#242320` | text, sidebar, dark sections, 3D backdrop |
| Champagne | `#B69B72` | primary actions, highlights, repaired code |
| Soft Taupe | `#D8CFC0` | cards, surfaces, dividers on ivory |
| Stone | `#E9E3D9` | borders, inactive states |
| Success | `#6B8F71` | tests passed, fix verified |
| Retry | `#D4A85F` | retrying with error feedback |
| Error | `#C96B6B` | failing test, bug found |
| Neutral | `#A8A49E` | queued, inactive, pending |

Champagne, Retry and Error are too light for small text on Warm Ivory, so `styles.css` adds
darker "-ink" shades of the same hues for text there (4.5:1 or better); the base colours are
used as fills on ivory and as text on Obsidian. Headings are Playfair Display, body and UI are
Inter, code is JetBrains Mono.

## Where things are

| Path | What |
|---|---|
| `src/content.ts` | all landing-page copy |
| `src/three/graph.ts` | the deterministic "codebase" graph (functions, files, calls) |
| `src/three/Constellation.tsx` | the 3D scene; reads a plain `GraphState` every frame |
| `src/three/state.ts` | the scene state that GSAP tweens (fault, scan, rank, tests, heal…) |
| `src/landing/` | the landing sections; `Hero.tsx` plays the repair, `Story.tsx` scrubs it on scroll |
| `src/app/` | the app pages: `NewRepair`, `RunView` (live stream), `History`, `ResultsPage`, `SystemPage` |
| `src/api.ts` | typed client for the API; progress arrives as newline-delimited JSON |

three.js loads only with a 3D scene (its own chunk), and the canvases stop rendering when
they are off screen. With `prefers-reduced-motion` the hero shows the finished repair, the
story is a static list, and smooth scrolling is off. Without WebGL an SVG drawing stands in.

## Results on the landing page

The landing page reads `results/metrics/metrics.csv` through `/api/results` and shows only
configurations run on at least 10 bugs. Correct and overfitting rates appear only after the
patches have been reviewed (`python -m experiments.review_sheet`); before that they are shown
as unknown, never as 0.
