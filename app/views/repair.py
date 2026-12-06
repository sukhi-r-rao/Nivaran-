"""Repair page: pick a bug, choose settings, run a repair as a background job."""

from __future__ import annotations

import time

import streamlit as st

from components.ui import (
    benchmark_bug_ids,
    get_bug,
    get_queue,
    has_api_key,
    local_llm_status,
    make_llm,
    render_events,
    show_repair,
)

RETRIEVERS = {"Hybrid": "hybrid", "Plain RAG": "plain_rag", "Whole file": "whole_file",
              "None": "none"}


def sidebar() -> dict:
    """All inputs; returns the chosen settings."""
    sb = st.sidebar
    sb.header("Repair settings")
    source = sb.radio("Source", ["Benchmark bug", "Upload project"], horizontal=True)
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
    s["mode"] = sb.segmented_control("Mode", ["Pipeline", "Agent"], default="Pipeline") \
        or "Pipeline"
    if s["mode"] == "Pipeline":
        s["retriever"] = RETRIEVERS[sb.selectbox("Retrieval", list(RETRIEVERS))]
        s["rounds"] = sb.segmented_control("Feedback rounds", [0, 1, 3], default=3)
        if s["rounds"] is None:
            s["rounds"] = 3
    else:
        sb.caption("Agent mode: test-writer → Debug Agent (max 10 steps) → reviewer; "
                   "falls back to the pipeline if the agent fails.")
    key = has_api_key()
    s["model"] = sb.radio("Model", ["Local", "API"], horizontal=True, disabled=not key,
                          help=None if key else "Set NIVARAN_API_KEY to enable the API model.")
    s["run"] = sb.button("Run repair", type="primary", icon=":material/play_arrow:",
                         use_container_width=True)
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
    return bug


def submit(s: dict, bug) -> str | None:
    """Queue the repair; returns the job id (or None after showing why not)."""
    if s["model"] == "Local":
        ok, msg = local_llm_status()
        if not ok:
            st.error(msg)
            return None
    llm = make_llm(s["model"])
    agent = s["mode"] == "Agent"
    cfg = {"name": f"app_{'b5plus' if agent else s['retriever']}", "dataset": bug.dataset,
           "mode": "agent_plus" if agent else "pipeline",
           "retriever": "hybrid" if agent else s["retriever"],
           "feedback_rounds": s.get("rounds", 1), "samples": 1}
    from experiments.run import run_one
    settings = {"bug_id": bug.bug_id, "mode": s["mode"], "model": s["model"],
                "retriever": cfg["retriever"], "feedback_rounds": cfg["feedback_rounds"]}
    job = get_queue().submit(bug.bug_id, settings, lambda emit: run_one(bug, cfg, llm, emit))
    return job.id


def _header(job) -> None:
    q = get_queue()
    mode = job.settings.get("mode", "")
    st.subheader(f"Repairing `{job.title}` · {mode}")
    if job.status == "queued":
        st.info(f"Queued: {q.position(job.id)} job(s) ahead. The local model runs one "
                "repair at a time.", icon=":material/hourglass_top:")
    elif job.status == "running":
        last = job.events[-1]["event"].replace("_", " ") if job.events else "starting"
        st.caption(f":material/progress_activity: Running for "
                   f"{time.time() - (job.started or time.time()):.0f}s · {last}. "
                   "You can leave this page; the repair keeps running and appears in "
                   "History.")
    if q.cancel_requested(job.id):
        st.warning("Cancelling: the repair stops after the current model call or test "
                   "run.", icon=":material/cancel:")
    elif st.button("Cancel repair", icon=":material/cancel:", key=f"cancel_{job.id}"):
        q.cancel(job.id)
        st.rerun(scope="fragment")


@st.fragment(run_every=1.0)
def watch(job_id: str) -> None:
    """Live progress of an active job; reruns the page once it finishes."""
    q = get_queue()
    job = q.get(job_id)
    if job is None or not job.active:
        st.rerun()
    _header(job)
    render_events(q.live_events(job_id), job.settings.get("mode") == "Agent")


def show_finished(job) -> None:
    q = get_queue()
    res = q.result_object(job.id)
    st.subheader(f"`{job.title}` · {job.settings.get('mode', '')}")
    if job.status == "failed":
        st.error(f"Nivaran could not finish: {job.error}")
        tb = [e["text"] for e in job.events if e.get("event") == "traceback"]
        if tb:
            with st.expander("Traceback"):
                st.code(tb[-1])
        return
    if job.status == "interrupted":
        st.warning("The app stopped before this repair finished. Run it again.")
        return
    if job.status == "cancelled":
        st.info(f"Repair cancelled ({job.error}).", icon=":material/cancel:")
        return
    if res is None:
        st.info("This repair ran before the app restarted; its summary is in History.")
        st.page_link("views/history.py", label="Open History", icon=":material/history:")
        return
    if res.status == "error" and res.error == "bug not reproduced":
        st.info("The tests already pass, so there is no bug to fix.")
        return
    show_repair(res, job.settings.get("mode") == "Agent",
                f"{job.title.replace('/', '_')}.patch")


st.title("Repair a bug")
settings = sidebar()
if settings["run"]:
    the_bug = build_bug(settings)
    if the_bug is not None:
        new_id = submit(settings, the_bug)
        if new_id:
            st.session_state["job_id"] = new_id

job_id = st.session_state.get("job_id")
current = get_queue().get(job_id) if job_id else None
if current is None:
    st.info("Pick a benchmark bug (try `quixbugs/gcd`) or upload a project in the sidebar, "
            "then press **Run repair**.", icon=":material/arrow_back:")
elif current.active:
    watch(current.id)
else:
    show_finished(current)
