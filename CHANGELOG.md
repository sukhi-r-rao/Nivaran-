# Changelog

All notable changes. Dates are YYYY-MM-DD.

## Unreleased

### Added
- BugsInPy setup: an image per requirements file, a timeout on every package install, and 24 verified bugs (thefuck and sanic) in `data/bugsinpy_verified.txt`.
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
