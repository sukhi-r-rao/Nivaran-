# Changelog

All notable changes. Dates are YYYY-MM-DD.

## Unreleased

### Added
- Web app front end: Home landing page with live numbers from this machine, a History page,
  shared navigation with status lights (local model, Docker sandbox, API key), light and
  dark themes.
- Repairs from the web app run in a background job queue: progress is shown live, survives
  page reloads, and every run is kept in History with its patch.
- App page tests (Streamlit AppTest), tests for the LLM clients, planted-bug loading, the
  report and the review sheet; coverage measured in CI with an 80 % minimum (85 % now).
- `.gitattributes` (LF everywhere), pre-commit hooks, CONTRIBUTING.md.

### Fixed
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
