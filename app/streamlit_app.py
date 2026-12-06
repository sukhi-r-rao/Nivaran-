"""Nivaran web app — Repair page.  Run:  streamlit run app/streamlit_app.py"""

from __future__ import annotations

import streamlit as st

from components import agent_trace, auth
from components.ui import (
    benchmark_bug_ids,
    get_bug,
    has_api_key,
    local_llm_status,
    make_llm,
    run_in_background,
    show_attempt,
    show_failure,
    show_result,
    show_retrieval,
)

st.set_page_config(page_title="Nivaran · Repair", page_icon="🩹", layout="wide")
auth.gate()

RETRIEVERS = {"Hybrid": "hybrid", "Plain RAG": "plain_rag", "Whole file": "whole_file",
              "None": "none"}


def sidebar() -> dict:
    """All inputs; returns the chosen settings."""
    sb = st.sidebar
    sb.header("Repair settings")
    source = sb.radio("Source", ["Benchmark bug", "Upload project"])
    s = {"source": source}
    if source == "Benchmark bug":
        ids = benchmark_bug_ids()
        if not ids:
            sb.warning("No verified benchmark bugs found. Run `python scripts/"
                       "fetch_quixbugs.py` and `python scripts/verify_quixbugs.py`.")
        default = ids.index("quixbugs/gcd") if "quixbugs/gcd" in ids else 0
        s["bug_id"] = sb.selectbox("Bug", ids, index=default if ids else None)
    else:
        s["upload"] = sb.file_uploader("Project (.zip, up to 50 MB)", type=["zip"])
        s["description"] = sb.text_area("Bug description (required)",
                                         placeholder="What goes wrong, and how to trigger it")
        s["test_cmd"] = sb.text_input("Test command", value="pytest")
    s["mode"] = sb.radio("Mode", ["Pipeline", "Agent"], horizontal=True)
    if s["mode"] == "Pipeline":
        s["retriever"] = RETRIEVERS[sb.selectbox("Retrieval", list(RETRIEVERS))]
        s["rounds"] = sb.radio("Feedback rounds", [0, 1, 3], index=2, horizontal=True)
    else:
        sb.caption("Agent mode: test-writer → Debug Agent (max 10 steps) → reviewer; "
                   "falls back to the pipeline if the agent fails.")
    key = has_api_key()
    s["model"] = sb.radio("Model", ["Local", "API"], horizontal=True, disabled=not key,
                          help=None if key else "Set NIVARAN_API_KEY to enable the API model.")
    s["run"] = sb.button("Run", type="primary", use_container_width=True)
    return s


def build_bug(s: dict):
    """The Bug to repair, or None after showing why not."""
    if s["source"] == "Benchmark bug":
        return get_bug(s["bug_id"]) if s.get("bug_id") else None
    from nivaran.datasets.upload import UploadError, bug_from_upload, sandbox_upload
    from nivaran.sandbox import SandboxUnavailable
    if s.get("upload") is None:
        st.error("Choose a .zip file to upload.")
        return None
    try:
        bug = bug_from_upload(s["upload"].getvalue(), s.get("description", ""),
                              s.get("test_cmd", "pytest"))
        with st.spinner("Preparing the Docker sandbox (first time: builds the image)…"):
            sandbox_upload(bug)
    except (UploadError, SandboxUnavailable) as e:
        st.error(str(e))
        return None
    except RuntimeError as e:
        st.error(f"Could not prepare the sandbox: {e}")
        return None
    st.info("The uploaded project's tests run in the Docker sandbox: no network, limited "
            "CPU and memory.")
    return bug


def run(s: dict, bug) -> None:
    """Run the repair with live progress and keep the result in the session."""
    if s["model"] == "Local":
        ok, msg = local_llm_status()
        if not ok:
            st.error(msg)
            return
    llm = make_llm(s["model"])
    agent = s["mode"] == "Agent"
    cfg = {"name": f"app_{'b5plus' if agent else s['retriever']}", "dataset": bug.dataset,
           "mode": "agent_plus" if agent else "pipeline",
           "retriever": "hybrid" if agent else s["retriever"],
           "feedback_rounds": s.get("rounds", 1), "samples": 1}
    from experiments.run import run_one

    st.subheader(f"Repairing `{bug.bug_id}`")
    status = st.status("Repairing…", expanded=False)
    step1 = st.container()
    step1.markdown("#### Step 1 · Reproduce")
    if agent:
        trace = st.container()
        trace.markdown("#### Agent trace")
    else:
        step2 = st.container()
        step2.markdown("#### Step 2 · Retrieved code")
        step3 = st.container()
        step3.markdown("#### Step 3 · Attempts")

    def on_event(event: str, data: dict) -> None:
        if event == "reproduced" and data["failure"] is not None:
            with step1:
                show_failure(data["failure"])
                if data["failure"].status not in ("fail", "timeout"):
                    st.info("The tests already pass, so there is no bug to fix.")
        elif agent:
            with trace:
                if event == "test_writer" and data.get("status") == "done":
                    agent_trace.render_repro(data.get("test"), data.get("result"),
                                             data.get("raw", ""))
                elif event == "step":
                    agent_trace.render_step(data["step"])
                elif event == "reviewer":
                    agent_trace.render_verdict(data["verdict"])
                elif event == "fallback":
                    st.warning(f"Agent failed ({data.get('reason')}); running the fixed "
                               "pipeline (hybrid retrieval, 1 feedback round).")
                elif event == "attempt":
                    show_attempt(data["attempt"])
        elif event == "retrieved":
            with step2:
                show_retrieval(data["retrieval"])
        elif event == "attempt":
            with step3:
                show_attempt(data["attempt"])

    try:
        res = run_in_background(lambda emit: run_one(bug, cfg, llm, emit), on_event,
                                status, "Repairing")
    except Exception as e:
        status.update(label="Failed", state="error")
        st.error(f"Nivaran could not finish: {e}")
        return
    status.update(label=f"Done in {res.seconds:.0f}s", state="complete")
    if res.status == "error" and res.error == "bug not reproduced":
        st.info("The tests already pass, so there is no bug to fix.")
        return
    st.markdown("#### Result")
    show_result(res, f"{bug.bug_id.replace('/', '_')}.patch")
    st.session_state["last"] = (bug.bug_id, s["mode"], res)


def show_saved() -> None:
    """Re-render the last result after a rerun (e.g. after clicking Download)."""
    bug_id, mode, res = st.session_state["last"]
    st.subheader(f"Last repair: `{bug_id}` ({mode})")
    if res.failure:
        with st.expander("Step 1 · Reproduce"):
            show_failure(res.failure)
    if res.agent_steps:
        with st.expander("Agent trace", expanded=True):
            if res.repro_test is not None or mode == "Agent":
                agent_trace.render_repro(res.repro_test)
            for step in res.agent_steps:
                agent_trace.render_step(step)
            agent_trace.render_verdict(res.reviewer)
    if res.retrieval and not res.agent_steps:
        with st.expander("Step 2 · Retrieved code"):
            show_retrieval(res.retrieval)
    if res.attempts:
        with st.expander("Attempts" + (" (fallback pipeline)" if res.fallback else ""),
                         expanded=not res.agent_steps):
            for att in res.attempts:
                show_attempt(att)
    show_result(res, f"{bug_id.replace('/', '_')}.patch")


st.title("🩹 Nivaran")
st.caption("An agentic RAG framework for test-verified bug repair — find the bug, fix it, "
           "prove it with the tests.")
settings = sidebar()
if settings["run"]:
    the_bug = build_bug(settings)
    if the_bug is not None:
        run(settings, the_bug)
elif "last" in st.session_state:
    show_saved()
else:
    st.info("Pick a benchmark bug (try `quixbugs/gcd`) or upload a project in the sidebar, "
            "then press **Run**.")
