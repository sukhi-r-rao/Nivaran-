"""Central paths and defaults. Every setting can be overridden with an environment
variable of the same name prefixed with ``NIVARAN_`` (e.g. ``NIVARAN_TOP_K=10``)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    return os.environ.get(f"NIVARAN_{name}", default)


# Pinned QuixBugs commit, so every run uses the same bugs and tests.
QUIXBUGS_COMMIT = "4257f44b0ff1181dedaedee6a447e133219fcebf"
QUIXBUGS_DIR = Path(_env("QUIXBUGS", str(ROOT / "data" / "QuixBugs")))
DATA_DIR = Path(_env("DATA", str(ROOT / "data")))
RESULTS_DIR = Path(_env("RESULTS", str(ROOT / "results")))

# Test execution
TEST_TIMEOUT_S = int(_env("TEST_TIMEOUT", "60"))          # whole pytest run
PER_TEST_TIMEOUT_S = int(_env("PER_TEST_TIMEOUT", "10"))  # each test case
SNIPPET_TIMEOUT_S = int(_env("SNIPPET_TIMEOUT", "10"))    # agent run_snippet

# LLMs
OLLAMA_HOST = _env("OLLAMA_HOST", "http://localhost:11434")
LOCAL_MODEL = _env("LOCAL_MODEL", "qwen2.5-coder:7b-instruct")
API_MODEL = _env("API_MODEL", "claude-opus-5-5")
API_EFFORT = _env("API_EFFORT", "medium")
LLM_TIMEOUT_S = int(_env("LLM_TIMEOUT", "600"))

# Docker sandbox (nivaran/sandbox.py)
SANDBOX_IMAGE = _env("SANDBOX_IMAGE", "nivaran-sandbox:3.14")
SANDBOX_CPUS = _env("SANDBOX_CPUS", "2")
SANDBOX_MEMORY = _env("SANDBOX_MEMORY", "2g")
SANDBOX_PIDS = int(_env("SANDBOX_PIDS", "256"))
# "1": run every test run (benchmarks too) in Docker, not only uploads and snippets.
SANDBOX_ALL = _env("SANDBOX_ALL", "0") == "1"

# Retrieval
# Embedding backend: "ollama" (default; no PyTorch needed) or "sentence-transformers"
# (the spec's jina model; blocked by Windows Smart App Control on the dev machine).
EMBED_BACKEND = _env("EMBED_BACKEND", "ollama")
EMBED_MODEL = _env("EMBED_MODEL", "qwen3-embedding:0.6b" if EMBED_BACKEND == "ollama"
                   else "jinaai/jina-embeddings-v2-base-code")
TOP_K = int(_env("TOP_K", "5"))
CONTEXT_CHAR_BUDGET = int(_env("CONTEXT_CHAR_BUDGET", "24000"))
ERROR_CHAR_BUDGET = int(_env("ERROR_CHAR_BUDGET", "3000"))

# Reproducibility / agent
SEED = int(_env("SEED", "42"))
AGENT_MAX_STEPS = int(_env("AGENT_MAX_STEPS", "10"))
CACHE_DIR = Path(_env("CACHE_DIR", str(ROOT / ".nivaran_cache")))


def api_key() -> str | None:
    """The API key, read only from NIVARAN_API_KEY. Never log or store it."""
    return os.environ.get("NIVARAN_API_KEY") or None


def app_password() -> str | None:
    """Web-app password, read only from NIVARAN_APP_PASSWORD. Never log or store it."""
    return os.environ.get("NIVARAN_APP_PASSWORD") or None
