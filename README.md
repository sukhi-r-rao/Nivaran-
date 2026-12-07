# Nivaran

[![CI](https://github.com/sukhi-r-rao/Nivaran-/actions/workflows/ci.yml/badge.svg)](https://github.com/sukhi-r-rao/Nivaran-/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/python-3.12%20%7C%203.14-blue) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

*Nivaran* (Hindi/Sanskrit: "remedy") — an agentic RAG framework for test-verified bug repair in
Python. Given a project, a bug description and a failing test, Nivaran finds the buggy function,
asks an LLM for a fix, and keeps only fixes that make the tests pass.

Two ways to repair:

- **Pipeline** — reproduce → retrieve (none / whole file / plain RAG / hybrid) → generate → test,
  with up to *n* feedback rounds that show the model its test failure.
- **Agent** — a ReAct Debug Agent with six tools (`search_code`, `read_function`, `run_tests`,
  `run_snippet`, `write_patch`, `finish`), plus a test-writer and a reviewer in *Agent+* mode.
  If the agent fails it falls back to the pipeline (hybrid retrieval, 1 feedback round).

No agent frameworks: the loop, tools and JSON validation (pydantic) are plain Python.

---

## 1. Setup from zero (Windows 11)

Everything below runs natively in PowerShell. Linux/macOS work the same way
(`source .venv/bin/activate` instead of the activate script).

### 1.1 Python and packages

Python 3.10+ (3.14 was used for development).

```powershell
cd C:\path\to\NIvaran
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If `pip` times out on a slow connection: `pip install --timeout 60 --retries 10 -r requirements.txt`.

Optional extras: `pip install -r requirements-embeddings.txt` adds the spec's
sentence-transformers embedding model and FAISS (not needed with the default Ollama
embeddings). The package itself installs with `pip install -e ".[app,dev]"`, which also
provides the `nivaran-run` and `nivaran-report` commands.

### 1.2 Ollama (local LLM and embeddings)

```powershell
winget install Ollama.Ollama
ollama pull qwen2.5-coder:7b-instruct     # repair model (~4.7 GB)
ollama pull qwen3-embedding:0.6b          # code embeddings (~0.6 GB)
```

Ollama starts in the tray after install. If it is not running: `ollama serve`.
Check it with `ollama list`.

### 1.3 Docker sandbox (needed for agents and uploads)

Model-written snippets (the agent's `run_snippet`) and uploaded projects only ever run inside
a hardened container: no network, CPU/memory/process limits, all capabilities dropped,
read-only root filesystem, non-root user. Install and start Docker Desktop; the image
`nivaran-sandbox:3.14` (`docker/sandbox.Dockerfile`) is built automatically on first use.

```powershell
winget install Docker.DockerDesktop      # then start Docker Desktop once
docker info                               # must answer without an error
```

Without Docker the pipeline configurations still run; agent configurations are skipped with a
message and the app refuses uploads. `NIVARAN_SANDBOX_ALL=1` runs every benchmark test run in
the sandbox too.

### 1.4 API model (optional)

The reference model is Anthropic Claude (`claude-opus-5-5`). Set the key for the current
PowerShell session only — it is read from `NIVARAN_API_KEY` and never logged or written:

```powershell
$env:NIVARAN_API_KEY = "<your key>"
```

Without the key, API configurations are skipped with a message and the app's *API* option is
greyed out.

### 1.5 Benchmarks

```powershell
python scripts/fetch_quixbugs.py       # clone QuixBugs at the pinned commit into data/
python scripts/verify_quixbugs.py      # buggy must fail, fix must pass: expect 40/40
python scripts/verify_planted.py       # planted bugs (after data/planted/bugs.yaml is filled)
python scripts/setup_bugsinpy.py       # BugsInPy, needs Docker Desktop running
```

### 1.6 Check the install

```powershell
pytest --cov              # fast suite (< 2 min, no models needed, coverage ≥ 80 %)
pytest -m slow            # embedding + Docker sandbox tests (need Ollama / Docker)
ruff check .
```

---

## 2. Using it

### 2.1 Web app

```powershell
streamlit run app/streamlit_app.py
```

- **Home** — what Nivaran does, plus live numbers from this machine: verified bugs per
  dataset, experiment configurations, runs logged so far, and whether the local model and
  the Docker sandbox are available.
- **Repair** — pick a benchmark bug (try `quixbugs/gcd`) or upload a zipped project, choose
  Pipeline/Agent, retrieval, feedback rounds and model, press **Run repair**. The repair runs
  as a background job (one at a time); the page shows the failing test, the retrieved code
  and every attempt as they happen, then the final diff (downloadable). Reloading the page
  or leaving it does not stop the repair.
- **Compare** — Pipeline B4-3 vs Agent B5+ on one bug, side by side.
- **Results** — tables and charts from `results/metrics/`.
- **History** — every repair started from the app (kept in `results/app_runs/`), with its
  settings, timing, progress events and patch.

The sidebar shows status lights for the local model, the Docker sandbox and the API key. The
app follows your system's light/dark setting (change it under ⋮ → Settings).

Uploaded projects (zip, at most 50 MB, 200 MB unpacked) run only in the Docker sandbox; a
`requirements.txt` in the project is installed into a per-project image first.

**Login.** On your own machine the app serves on `localhost` only and needs no password. To
serve it to others, set a password first — without one the app refuses to run on a
non-local address:

```powershell
$env:NIVARAN_APP_PASSWORD = "<choose one>"
streamlit run app/streamlit_app.py --server.address 0.0.0.0
```

Put a TLS reverse proxy in front of it for anything beyond a trusted network.

**In Docker** (app + Ollama):

```powershell
$env:NIVARAN_APP_PASSWORD = "<choose one>"
docker compose up -d
docker compose exec ollama ollama pull qwen2.5-coder:7b-instruct
docker compose exec ollama ollama pull qwen3-embedding:0.6b
```

then open http://localhost:8501. Uploads from inside the container need the Docker socket
(see the comment in `docker-compose.yml` — it gives the container control of the host's
Docker, so only enable it on a machine you trust).

### 2.2 Experiments

Each file in `experiments/configs/` is one configuration, named `{dataset}_{id}_{model}.yaml`:

| id | meaning |
|----|---------|
| `b0` | no retrieval (description + error only) |
| `b1` | whole buggy file |
| `b2` | plain RAG (40-line windows, embeddings only) |
| `b3` | hybrid: stack trace + BM25 + embeddings, fused with RRF |
| `b4-1`, `b4-3` | B3 + 1 / 3 feedback rounds |
| `b4-ctrl2`, `b4-ctrl4` | pass@k sampling control (k = 2, 4 samples, no feedback) |
| `b5` | Debug Agent |
| `b5plus` | Agent+ (test-writer + Debug Agent + reviewer) |
| `oracle` | the ground-truth function is given |

```powershell
# one configuration
python -m experiments.run --config experiments/configs/quixbugs_b4-3_local.yaml
# a few bugs only (quick check)
python -m experiments.run --config experiments/configs/quixbugs_b5_local.yaml --bugs quixbugs/gcd,quixbugs/sieve
# everything
python -m experiments.run --all
```

Runs **resume**: bugs already in `results/logs/<config>.jsonl` are skipped. Use `--fresh` to
start a configuration over.

### 2.3 Review and report

```powershell
python -m experiments.review_sheet export    # results/reviews/review.csv: label each passing patch
python -m experiments.review_sheet import    # -> results/reviews/labels.json
python -m experiments.report                 # results/metrics/*.csv + charts (*.png)
```

A passing patch is *plausible*; it is *correct* only after review (patches identical to the gold
fix are auto-labelled). `report` writes metrics, Recall@k, McNemar tests and the failure
analysis.

---

## 3. Adding things

### A new configuration

Copy a YAML in `experiments/configs/` and change the fields:

```yaml
name: quixbugs_b4-3_local      # must equal the file name
dataset: quixbugs               # quixbugs | planted | bugsinpy
retriever: hybrid               # none | whole_file | plain_rag | hybrid | oracle
mode: pipeline                  # pipeline | agent | agent_plus
feedback_rounds: 3
samples: 1                      # > 1 = pass@k control (temperature 0.8)
model: local                    # local | api
top_k: 5
bugs: all                       # or a list of bug ids
```

### A new planted bug

Add an entry to `data/planted/bugs.yaml` (format in the file's header: clean commit, buggy
file/function, bug type, a description that never names the function, the failing test, and
the bug as a unified diff), then run `python scripts/verify_planted.py`. Only bugs whose buggy
version fails and clean version passes are used.

### A new dataset

Write `nivaran/datasets/<name>.py` with `load(verified_only=True) -> list[Bug]` and register it
in `nivaran/datasets/__init__.py`. A `Bug` whose `meta["docker_image"]` is set is tested in
Docker automatically.

---

## 4. Configuration

All settings live in `nivaran/config.py` and can be overridden with `NIVARAN_*` environment
variables, e.g.:

| variable | default |
|----------|---------|
| `NIVARAN_LOCAL_MODEL` | `qwen2.5-coder:7b-instruct` |
| `NIVARAN_API_MODEL` | `claude-opus-5-5` |
| `NIVARAN_API_EFFORT` | `medium` |
| `NIVARAN_EMBED_BACKEND` | `ollama` (or `sentence-transformers`) |
| `NIVARAN_EMBED_MODEL` | `qwen3-embedding:0.6b` (jina model for sentence-transformers) |
| `NIVARAN_OLLAMA_HOST` | `http://localhost:11434` |
| `NIVARAN_TOP_K` | `5` |
| `NIVARAN_TEST_TIMEOUT` / `NIVARAN_PER_TEST_TIMEOUT` | `60` / `10` seconds |
| `NIVARAN_SEED` | `42` |
| `NIVARAN_SANDBOX_IMAGE` | `nivaran-sandbox:3.14` |
| `NIVARAN_SANDBOX_CPUS` / `NIVARAN_SANDBOX_MEMORY` / `NIVARAN_SANDBOX_PIDS` | `2` / `2g` / `256` |
| `NIVARAN_SANDBOX_ALL` | unset (`1` = run all tests in the sandbox) |
| `NIVARAN_APP_PASSWORD` | unset (web app on localhost only) |

Indexes are cached in `.nivaran_cache/` by project content + embedding model; delete the folder
to rebuild. Decisions not fixed by the specification are listed in
[docs/DECISIONS.md](docs/DECISIONS.md).

---

## 5. Layout

```
nivaran/
  config.py              settings (env-overridable)
  runner.py              run pytest on a patched temp copy (or in Docker); pass/fail/error/timeout
  types.py               Chunk, Attempt, RepairResult, ...
  datasets/              quixbugs, planted, bugsinpy, upload (zip)
  indexing/              tree-sitter chunker, BM25, embeddings + vector index, cache
  retrieval/             stack trace, baselines (B0-B2, oracle), hybrid (RRF)
  llm/                   Ollama and Claude clients, prompt templates
  patching/              extract the function from a reply, splice it into the file, diff
  pipeline.py            reproduce -> retrieve -> generate -> test (+ feedback, pass@k)
  agent/                 Debug Agent, tools, test-writer, reviewer, JSON schemas
  logging.py             JSONL logs with resume
experiments/             run.py, configs/, metrics.py, review_sheet.py, report.py
app/                     Streamlit app (Repair, Compare, Results)
scripts/                 fetch/verify benchmarks
tests/                   unit tests (pytest)
```

Runner result labels: `pass` (all tests pass), `fail` (a test fails; the error is fed back),
`error` (does not import/collect), `timeout` (per-test limit or whole run killed).

---

## 6. Troubleshooting

**"Cannot reach Ollama"** — start it (`ollama serve` or the tray app) and check
`ollama list` shows both models. A different host/port: set `NIVARAN_OLLAMA_HOST`.

**"Ollama embedding model ... not found"** — `ollama pull qwen3-embedding:0.6b`.

**"An Application Control policy has blocked this file"** — Windows Smart App Control blocks
some native libraries (PyTorch, FAISS). Nivaran does not need them by default: embeddings come
from Ollama and the vector index falls back to NumPy. Only `NIVARAN_EMBED_BACKEND=sentence-transformers`
needs PyTorch.

**Slow generation / GPU** — Ollama uses the GPU automatically when it finds one
(`ollama ps` shows `100% GPU`). On CPU the 7B model takes roughly 30–120 s per reply; use
`--bugs` for quick checks. Out of GPU memory: close other GPU apps, or run a smaller
`NIVARAN_LOCAL_MODEL` (record it in DECISIONS — results are not comparable).

**Docker** — BugsInPy and uploaded projects need Docker Desktop running (`docker info`). Build
the base image once: `docker build -t nivaran-base:3.11 --build-arg PYTHON_VERSION=3.11 .`

**Tests time out on Windows** — the runner kills the whole process tree with `taskkill /T /F`;
QuixBugs `bitcount` and `sqrt` loop forever when buggy and correctly report `timeout`.

**API errors** — `NIVARAN_API_KEY` not set → API configs are skipped. Rate limits and 5xx
errors are retried 3 times (2/4/8 s).

---

## Notes for the paper

- QuixBugs is pinned to commit `4257f44b0f`. Each program is one function in one file, so
  Recall@k is trivial there; compare retrieval on planted and BugsInPy bugs.
- QuixBugs is very likely in training data; report B0 results with that caveat.
- The Claude API takes no temperature/seed, so API runs are not bit-for-bit reproducible.
