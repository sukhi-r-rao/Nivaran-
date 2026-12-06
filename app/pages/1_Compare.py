"""Compare page: Pipeline B4-3 vs Agent B5+ on one bug, side by side."""

from __future__ import annotations

import streamlit as st

from components import auth
from components.ui import (
    benchmark_bug_ids,
    get_bug,
    has_api_key,
    local_llm_status,
    make_llm,
    run_in_background,
    show_result,
)
from nivaran.logging import log_path, read_log
from nivaran.types import RepairResult

st.set_page_config(page_title="Nivaran · Compare", page_icon="⚖️", layout="wide")
auth.gate()
st.title("⚖️ Pipeline vs Agent")

ids = benchmark_bug_ids()
if not ids:
    st.warning("No verified benchmark bugs found.")
    st.stop()
bug_id = st.selectbox("Bug", ids, index=ids.index("quixbugs/gcd") if "quixbugs/gcd" in ids
                      else 0)
model = st.radio("Model", ["Local", "API"], horizontal=True, disabled=not has_api_key())
mkey = "api" if model == "API" else "local"
ds = bug_id.split("/")[0]
CONFIGS = {"Pipeline B4-3": {"name": f"{ds}_b4-3_{mkey}", "mode": "pipeline",
                             "retriever": "hybrid", "feedback_rounds": 3, "samples": 1},
           "Agent B5+": {"name": f"{ds}_b5plus_{mkey}", "mode": "agent_plus",
                         "retriever": "hybrid", "feedback_rounds": 0, "samples": 1}}


def from_log(cfg_name: str) -> dict | None:
    """The logged record for this bug in an experiment log, if any."""
    for r in read_log(log_path(cfg_name)):
        if r["bug_id"] == bug_id:
            return r
    return None


def summary(label: str, rec: dict) -> None:
    """Status, diff and cost of a logged record."""
    st.markdown(f"### {label}")
    ok = rec["status"] == "pass"
    (st.success if ok else st.error)(f"status: {rec['status']}" +
                                     (" (fallback)" if rec.get("fallback") else ""))
    n_steps, n_att = len(rec.get("agent_steps") or []), len(rec.get("attempts") or [])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Steps / attempts", n_steps or n_att)
    c2.metric("Time", f"{rec['seconds']:.1f}s")
    c3.metric("LLM calls", rec["llm_calls"])
    c4.metric("Tokens", f"{rec['tokens_in'] + rec['tokens_out']:,}")
    if rec.get("final_diff"):
        st.code(rec["final_diff"], language="diff")
    if rec.get("reviewer"):
        st.caption(f"Reviewer: {rec['reviewer'].get('verdict')} — "
                   f"{rec['reviewer'].get('reason', '')}")


col_load, col_run = st.columns(2)
load = col_load.button("Load from experiment logs", use_container_width=True)
run = col_run.button("Run both now", type="primary", use_container_width=True)

if load:
    cols = st.columns(2)
    for col, (label, cfg) in zip(cols, CONFIGS.items()):
        with col:
            rec = from_log(cfg["name"])
            if rec:
                summary(label, rec)
            else:
                st.info(f"{label}: no log line for {bug_id} in `results/logs/"
                        f"{cfg['name']}.jsonl`. Run it here or with experiments.run.")

if run:
    if model == "Local":
        ok, msg = local_llm_status()
        if not ok:
            st.error(msg)
            st.stop()
    from experiments.run import run_one
    bug, llm = get_bug(bug_id), make_llm(model)
    results: dict[str, RepairResult] = {}
    for label, cfg in CONFIGS.items():
        box = st.status(f"Running {label}…")
        results[label] = run_in_background(
            lambda emit, c=cfg: run_one(bug, {**c, "dataset": ds}, llm, emit),
            lambda e, d: None, box, label)
        box.update(label=f"{label} done", state="complete")
    st.session_state["compare"] = (bug_id, results)

if "compare" in st.session_state and not load:
    bid, results = st.session_state["compare"]
    st.caption(f"Last run: `{bid}`")
    cols = st.columns(2)
    for col, (label, res) in zip(cols, results.items()):
        with col:
            st.markdown(f"### {label}")
            st.metric("Steps / attempts", len(res.agent_steps) or len(res.attempts))
            show_result(res, f"{bid.replace('/', '_')}_{label.split()[0].lower()}.patch")
