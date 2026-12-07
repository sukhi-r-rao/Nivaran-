# Nivaran web

The public landing page and the web app for Nivaran, built by one Vite project.

- `/` is the landing page, `index.html`: static HTML and CSS on the design-taste kit (copied into
  `public/assets/` and loaded as plain files by `src/landing/kit.ts`), with a 3D repair scene in
  three.js (`src/landing/repair3d.ts`) beside the four steps.
- `/app` is the live app, `app.html` (React + TypeScript + Tailwind v4): run a repair on a
  benchmark bug or an uploaded project, watch every step stream in, browse the history, the
  experiment results and the system status. It talks to `python -m nivaran.server`.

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

Open the site and use **Start a repair** or **Log in** to create an account or log in; you land in the app.
Accounts are stored in `.nivaran_data/accounts.sqlite3` (git-ignored; passwords hashed with
scrypt). The server only listens on localhost unless `NIVARAN_APP_PASSWORD` is set; then that
password is also the access code needed to sign up. The API key (`NIVARAN_API_KEY`) never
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
used as fills on ivory and as text on Obsidian. Type is Host Grotesk, code is JetBrains Mono;
corners are sharp.

## Where things are

| Path | What |
|---|---|
| `index.html` | the landing page: markup, page CSS and all copy |
| `public/assets/` | the design-taste kit (system, motion, layout, UI fragments, diagrams, icons) |
| `src/landing/kit.ts` | loads the kit's scripts in order |
| `src/landing/repair3d.ts` | the 3D repair scene in the "Four steps" section |
| `app.html` | the app's page; mounts `src/main.tsx` |
| `src/ui/AuthForm.tsx` | log in / sign up on `/app` |
| `src/app/` | the app pages: `NewRepair`, `RunView` (live stream), `History`, `ResultsPage`, `SystemPage` |
| `src/api.ts` | typed client for the API; progress arrives as newline-delimited JSON |

three.js loads only on the landing page (its own chunk), and the scene renders only on screen.
With `prefers-reduced-motion` it shows the finished repair, still; without WebGL, or when a
shader fails to link, a drawn still stays in its place.

## Results

The landing page states fixed facts only (40 QuixBugs bugs, 32 planted bugs, 7 setups). The
app's Results page reads `results/metrics/metrics.csv` through `/api/results` and lists every
run with its N. Correct and overfitting rates appear only after the patches have been reviewed
(`python -m experiments.review_sheet`); before that they are shown as unknown, never as 0.
