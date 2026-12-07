# Changelog

All notable changes. Dates are YYYY-MM-DD.

## Unreleased

### Changed
- `python -m nivaran.server` gzips the site and the JSON API (Starlette's own middleware); the live repair stream stays uncompressed so events arrive as they happen. Landing page: sections grow with their content at every width (at 320px the four-steps card ran into the next section), Quick start and Cite share the page's split line, the dark theme lights the panel grounds behind its cards, and the design kit's `system.js` is back to the kit's copy (code text is spared its placeholder outline from the page's CSS instead).
- Fixed: the built landing page showed the design kit's default palette (blue buttons, white ground, system font), because the build places the bundled stylesheet after the inline palette. The palette now outranks the kit's defaults wherever the stylesheet lands, the page's own section rules moved into the bundle, and a smoke test checks the built page's colour and font. `npm run shots` (with the built site served) writes a screenshot of every section at 390 and 1440 in both themes.
- Landing page fixes: the sandbox terminal shows `python_programs/gcd.py` patched and the test files unchanged; the hero and the run history share one app shell (New repair, History, Results, Compare, System) with dataset badges; failed steps show a cross instead of strikethrough; the reviewer card is a read-only verdict; the FAQ says Python 3.10+; "Log in" became a GitHub link and the account wording became install steps, since Nivaran runs locally; nav reads "How it works" and "Under the hood".
- Front end rebuilt. The landing page is now a static page (`web/index.html`) built with the design-taste kit: a hero with the run history and a live repair card, the app's history and a patch diff, the four steps beside a 3D repair scene (three.js: the faulty line turns red, is found, turned over into the fix, and six tests light green; pause button, still drawing without WebGL or with reduced motion), the parts of a repair, the seven setups and questions. Type is Host Grotesk and JetBrains Mono, with sharp corners.
- The app moved to `web/app.html` (served at `/app`) and now uses the landing page's type, sharp corners and a light log-in screen. "Log in" and "Start a repair" on the landing page lead straight to it.
- Removed the React landing page, the 3D lotus and constellation, GSAP, Lenis and React Three Fiber.

### Added
- Landing page tests: Playwright smoke tests on desktop and a 390px phone (loads with no console errors and no sideways overflow, a replay steps to its end, a history row opens its run, the results switch datasets, the theme is remembered, reduced motion keeps the replay still) and an axe check in light and dark (`npm run e2e` after `npm run build`, in the local Chrome). Scrollable output blocks can now be reached by keyboard, and upcoming replay steps keep 4.5:1 contrast.
- Landing page polish: a dark theme in the same warm tones that follows the system until the visitor picks one with the header toggle; the four steps are drawn flat from the gcd run (the failing tests, the functions ranked with the culprit in red, the changed line, the passing suite) in place of the 3D scene, so three.js is gone; a share image, favicon set, web manifest and robots.txt; the stat row sits two by two on phones and tablets; the header no longer crowds from 1024 to 1439; the kit's stylesheets ship as one minified file, the diagram script loads when a diagram is near, and the replay starts after the page has loaded; history rows open their run through a real button, and dimmed steps and dataset badges keep 4.5:1 contrast.
- Landing page quick start and citation: copyable install, model, benchmark and run commands for Windows PowerShell and for Linux and macOS, with the expected output and the requirements; a BibTeX entry for the software (the paper entry waits for the paper's URL); "Read the paper" in the hero; footer links to GitHub, the paper, the MIT licence and the README's sections.
- Landing page replay: the hero plays real logged runs step by step (reproduce, ranked suspects, each tool call and patch with its test result, the final diff or "Nothing kept"), with a run picker, play/pause, step back and forward, speed and restart; each step shows its pytest output, ranking, model reply or diff. History rows open their run in it. A new "When Nivaran can't fix it" section walks through a run that ended with no patch.
- `scripts/build_site_data.py` writes `web/src/data/site.json` from `results/` (dataset counts, per-setup rates, Recall@k, McNemar, replayable runs); `npm run build` runs it first. Every number on the landing page now comes from that file, and missing values show as "pending".
- BugsInPy setup: an image per requirements file, a timeout on every package install, and 24 verified bugs (thefuck and sanic) in `data/bugsinpy_verified.txt`.
- Accounts for the web app: sign up or log in from the landing page and go straight to the app; log out from the sidebar. Passwords are hashed with scrypt; accounts live in `.nivaran_data/` (never committed).
- New web front end (`web/`): a landing page with a 3D code constellation that plays the repair (a failing function turns red, a scan ranks the suspects, tests run, the fix turns it champagne), a scroll-pinned walk through the six steps, and the live app at `/app` to run repairs and watch every step stream in, with history, results and system status. Built in the owner's palette (Warm Ivory, Obsidian, Champagne) with Playfair Display and Inter.
- `python -m nivaran.server`: an HTTP API for the web front end (bugs, status, repairs with live progress, cancel, uploads, results) that also serves the built site; localhost only unless `NIVARAN_APP_PASSWORD` is set.
- MIT license.
- Cancel button for repairs (queued jobs never start; running jobs stop at the next step).
- Sandbox break-out tests on real Docker: non-root with no capabilities, read-only root,
  no network or DNS, endless loops killed, fork bombs held by the process limit.
- Web app front end: Home landing page with live numbers from this machine, a History page,
  shared navigation with status lights (local model, Docker sandbox, API key), light and
  dark themes.
- Repairs from the web app run in a background job queue: progress is shown live, survives
  page reloads, and every run is kept in History with its patch.
- App page tests (Streamlit AppTest), tests for the LLM clients, planted-bug loading, the
  report and the review sheet; coverage measured in CI with an 80 % minimum (85 % now).
- `.gitattributes` (LF everywhere), pre-commit hooks, CONTRIBUTING.md.

### Fixed
- CI: tests no longer need a model server (the agent's test-writer ignored
  `use_vectors=False`); CI fetches QuixBugs before the tests.
- The agent's `search_code` silently retried without embeddings when they failed; it now
  reports the error to the agent, so B5/B5+ always use the full hybrid signal.
- BugsInPy setup: UTF-16 requirements files, dependencies that were never installed (an
  error hidden by `|| true`), old pytest pins vs. pytest-timeout, and the failing test
  taken from the fixed commit as BugsInPy prescribes.
- Test output no longer contains terminal colour codes when the parent process forces
  colour (pytest now runs with `--color=no`); they reached both the page and the model's
  prompt.

## 1.0.0 — 2026-12-06

### Added
- Hardened Docker sandbox for agent snippets and uploaded projects; uploads are refused
  without Docker. Zip-bomb, symlink and path-traversal checks on uploads.
- Password login for the web app (`NIVARAN_APP_PASSWORD`); without it the app only serves on
  localhost.
- Agent loop detection (warning on a repeated call, stop on the third).
- `pyproject.toml`, split requirements, GitHub Actions CI, app Docker image and
  `docker-compose.yml` (app + Ollama), SECURITY.md.
- 20 more planted bugs (32 in total, all verified); `verify_planted.py` reports
  test-name leaks.

### Initial
- Pipeline (B0–B4) and agent (B5, B5+) repair, hybrid retrieval (stack trace + BM25 +
  embeddings), QuixBugs / planted / BugsInPy datasets, experiment runner, metrics, report
  and Streamlit app.
