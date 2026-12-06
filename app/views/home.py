"""Home: what Nivaran does, and live numbers from this machine."""

from __future__ import annotations

from collections import Counter

import streamlit as st
import yaml

from components import theme
from components.theme import card, grid, stat
from components.ui import ROOT, benchmark_bug_ids, system_status
from nivaran import config


@st.cache_data(ttl=30, show_spinner=False)
def numbers() -> dict:
    """Verified bugs, configurations and logged runs (no placeholders: all counted)."""
    from nivaran.logging import read_all_logs
    per_ds = Counter(b.split("/")[0] for b in benchmark_bug_ids())
    configs = []
    for p in sorted((ROOT / "experiments" / "configs").glob("*.yaml")):
        try:
            configs.append(yaml.safe_load(p.read_text(encoding="utf-8")) or {})
        except (OSError, yaml.YAMLError):
            continue
    local = [c for c in configs if str(c.get("name", "")).endswith("_local")]
    planned = sum(per_ds.get(c.get("dataset", ""), 0) * int(c.get("samples", 1) or 1)
                  for c in local)
    logs = read_all_logs()
    records = [r for recs in logs.values() for r in recs if "bug_id" in r]
    return {"per_ds": dict(per_ds), "bugs": sum(per_ds.values()), "configs": len(configs),
            "local": len(local), "runs": len(records), "planned": planned,
            "plausible": sum(1 for r in records if r.get("status") == "pass")}


n = numbers()
status = system_status()
DS_NAMES = {"quixbugs": "QuixBugs", "planted": "Planted", "bugsinpy": "BugsInPy"}
ds_text = " · ".join(f"{DS_NAMES.get(k, k)} {v}"
                     for k, v in sorted(n["per_ds"].items())) or "none yet"

st.html("""
<div class="nv-hero">
  <span class="nv-eyebrow">agentic RAG · test-verified · runs locally</span>
  <div class="nv-h1">Find the bug. Fix it.<br><span>Prove it with the tests.</span></div>
  <p class="nv-sub">Nivaran repairs bugs in Python projects and keeps only the fixes that
  make the failing tests pass.</p>
  <p class="nv-muted">Give it a project, a bug report and a failing test. It reproduces the
  failure, retrieves the code that matters, asks an LLM for a patch and runs the tests — as
  a fixed pipeline or as an agent that investigates with tools.</p>
  <div class="nv-term">$ nivaran repair quixbugs/gcd
[1/4] reproduce   1 failed   RecursionError in test_gcd
[2/4] retrieve    stack trace + BM25 + vectors → python_programs/gcd.py::gcd
[3/4] repair      <span class="del">-    return gcd(a % b, b)</span>
                  <span class="add">+    return gcd(b, a % b)</span>
[4/4] verify      <span class="ok">all tests pass</span></div>
</div>""")
c1, c2, c3 = st.columns(3)
c1.page_link("views/repair.py", label="Repair a bug", icon=":material/build:")
c2.page_link("views/compare.py", label="Pipeline vs agent", icon=":material/compare_arrows:")
c3.page_link("views/results.py", label="See results", icon=":material/bar_chart:")

theme.label("On this machine · live")
progress = n["runs"] / n["planned"] if n["planned"] else 0.0
st.html(grid([
    stat(n["bugs"], "verified benchmark bugs", theme.esc(ds_text)),
    stat(n["configs"], "experiment configurations", f"{n['local']} use the local model"),
    stat(n["runs"], "repair runs logged",
         f"{progress:.0%} of {n['planned']} planned local runs" if n["planned"] else
         "no experiments run yet", bar=progress),
    stat(n["plausible"], "plausible fixes",
         f"{n['plausible'] / n['runs']:.0%} of runs" if n["runs"] else "-"),
    stat("online" if status["llm_ok"] else "offline", "local model",
         f"{theme.dot(status['llm_ok'])}{theme.esc(status['model'])}"),
    stat("ready" if status["docker"] else "off", "Docker sandbox",
         f"{theme.dot(status['docker'])}"
         + ("agents and uploads enabled" if status["docker"] else
            "start Docker for agents and uploads")),
], "g5"))

theme.label("How it works")
st.html(grid([
    card("🧪 Reproduce", "Run the tests on the buggy code. No failing test, no repair — "
         "every fix must be proven.", "01"),
    card("🔎 Retrieve", "Fuse the stack trace, BM25 keyword search and code embeddings to "
         "find the buggy function.", "02"),
    card("🛠 Repair", "The LLM rewrites one function; the patch is spliced in and shown as "
         "a diff.", "03"),
    card("✅ Verify", "Tests run with time limits (untrusted code in a Docker sandbox). "
         "Failures feed back into another round; only passing patches are kept.", "04"),
], "g4"))

theme.label("Two ways to repair")
st.html(grid([
    card("⚙️ Pipeline", "Reproduce → retrieve → generate → test, with up to 3 feedback "
         "rounds. Predictable cost.", pills=[("B0 none", ""), ("B1 file", ""),
                                             ("B2 plain RAG", ""), ("B3 hybrid", "g"),
                                             ("B4 feedback", "g")]),
    card("🤖 Agent", "A ReAct Debug Agent with six tools — search, read, run tests, run "
         "snippets in the sandbox, patch, finish — plus a test-writer and a reviewer. Falls "
         "back to the pipeline if it gets stuck.",
         pills=[("B5 agent", "b"), ("B5+ agent + test-writer + reviewer", "b")]),
], "g2"))

theme.label("Built to be trusted")
st.html(grid([
    card("Test-verified", "A patch counts only when the project's own failing tests pass "
         "and nothing else breaks."),
    card("Sandboxed", "Uploads and model-written code run in Docker with no network, "
         "limited CPU, memory and processes, and a read-only root."),
    card("Local first", f"Runs on {theme.esc(config.LOCAL_MODEL)} via Ollama; the API model "
         "is optional and its key is never logged."),
    card("Reproducible", "Pinned models and seeds, JSONL logs per configuration, and a "
         "report script that rebuilds every table and chart."),
], "g4"))

st.html("<div class='nv-foot'>Nivaran — an agentic RAG framework for test-verified bug "
        "repair in Python. Settings and design decisions: README and docs/DECISIONS.md."
        "</div>")
