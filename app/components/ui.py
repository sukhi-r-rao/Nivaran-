"""Shared helpers for the Streamlit pages: bug lists, job queue, status, result rendering."""

from __future__ import annotations

import queue
import sys
import threading
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nivaran import config  # noqa: E402
from nivaran.datasets import load_dataset  # noqa: E402

from .theme import badge  # noqa: E402 - re-exported for the pages


@st.cache_resource(show_spinner=False)
def get_queue():
    """The app-wide background job queue (one worker: one repair at a time)."""
    from nivaran.jobs import JobQueue
    return JobQueue()


@st.cache_data(ttl=20, show_spinner=False)
def system_status() -> dict:
    """Local model, Docker sandbox and API key availability (refreshed every 20 s)."""
    from nivaran import sandbox
    ok, msg = local_llm_status()
    return {"llm_ok": ok, "llm_msg": msg, "model": config.LOCAL_MODEL,
            "docker": sandbox.available(refresh=True), "api": has_api_key()}


@st.cache_data(show_spinner=False)
def benchmark_bug_ids() -> list[str]:
    """Verified bug ids from every dataset present on this machine."""
    ids: list[str] = []
    for name in ("quixbugs", "planted", "bugsinpy"):
        try:
            ids += [b.bug_id for b in load_dataset(name)]
        except Exception:
            continue
    return ids


def get_bug(bug_id: str):
    """Load one benchmark bug by id."""
    for b in load_dataset(bug_id.split("/")[0]):
        if b.bug_id == bug_id:
            return b
    raise KeyError(bug_id)


def local_llm_status() -> tuple[bool, str]:
    """(ok, message) for the Ollama server and pinned model."""
    from nivaran.llm.ollama_client import OllamaClient
    return OllamaClient().available()


def has_api_key() -> bool:
    return bool(config.api_key())


def make_llm(model: str):
    """'Local' or 'API' -> LLM instance."""
    from nivaran.llm.api_client import get_llm
    return get_llm("api" if model == "API" else "local")


def run_in_background(fn, on_event, status_box=None, label="Working"):
    """Run fn(emit) in a thread; deliver events on the main thread and refresh a
    heartbeat at least every second. Returns fn's result (re-raises its exception)."""
    q: queue.Queue = queue.Queue()
    box: dict = {}

    def emit(event: str, data: dict) -> None:
        q.put((event, data))

    def worker() -> None:
        try:
            box["result"] = fn(emit)
        except BaseException as e:
            box["error"] = e
        finally:
            q.put(("__done__", {}))

    t = threading.Thread(target=worker, daemon=True)
    start = time.monotonic()
    t.start()
    last_event = "starting"
    while True:
        try:
            event, data = q.get(timeout=1.0)
        except queue.Empty:
            if status_box is not None:
                status_box.update(label=f"{label}… {last_event} "
                                        f"({time.monotonic() - start:.0f}s)")
            continue
        if event == "__done__":
            break
        last_event = event.replace("_", " ")
        on_event(event, data)
        if status_box is not None:
            status_box.update(label=f"{label}… {last_event} ({time.monotonic() - start:.0f}s)")
    if "error" in box:
        raise box["error"]
    return box["result"]


def show_failure(failure) -> None:
    """Failing test output, collapsed after the first 15 lines."""
    text = (failure.first_failure or failure.output_tail or "").rstrip()
    lines = text.splitlines()
    st.markdown(f"Tests on the buggy code: {badge(failure.status)} "
                f"({failure.passed} passed, {failure.failed} failed, {failure.errors} errors)",
                unsafe_allow_html=True)
    st.code("\n".join(lines[:15]) or "(no output)")
    if len(lines) > 15:
        with st.expander(f"Show all {len(lines)} lines"):
            st.code(text)


def show_retrieval(ret) -> None:
    """Ranked chunks table; each row expands to the code."""
    if ret is None or not ret.chunks:
        st.info("No code was retrieved (this retriever gives the model only the bug report).")
        return
    st.caption(f"Retriever: `{ret.method}` · {ret.seconds:.2f}s")
    st.dataframe([{"rank": sc.rank, "file": sc.chunk.file, "function": sc.chunk.qualname,
                   "score": round(sc.score, 4), "found by": " / ".join(sc.sources)}
                  for sc in ret.chunks], hide_index=True, use_container_width=True)
    for sc in ret.chunks:
        c = sc.chunk
        with st.expander(f"{sc.rank}. {c.file} · {c.qualname} (lines {c.start_line}-"
                         f"{c.end_line})"):
            st.code(c.source, language="python", line_numbers=True)


def show_attempt(att) -> None:
    """One attempt card: diff, test badge, explanation, tokens and seconds."""
    with st.container(border=True):
        status = att.test.status if att.test else None
        label = badge(status) if att.test else badge("error").replace("error", "not run")
        st.markdown(f"**Attempt {att.index + 1}** &nbsp; {label}", unsafe_allow_html=True)
        if att.parse_error:
            st.warning(f"Reply could not be used: {att.parse_error}")
        if att.diff:
            st.code(att.diff, language="diff")
        if att.explanation:
            st.caption(f"Explanation: {att.explanation}")
        if att.test and att.test.status != "pass" and att.test.first_failure:
            with st.expander("test output"):
                st.code(att.test.first_failure[-3000:])
        r = att.response
        if r:
            st.caption(f"tokens in/out: {r.prompt_tokens}/{r.completion_tokens} · "
                       f"{r.seconds:.1f}s · target: {att.target or '-'}")


def render_events(events: list[tuple[str, dict]], agent: bool) -> None:
    """Live view of a running repair, rebuilt from its (event, data) list."""
    failure = [d["failure"] for e, d in events if e == "reproduced" and d.get("failure")]
    st.markdown("#### Step 1 · Reproduce")
    if failure:
        show_failure(failure[0])
    else:
        st.caption("Running the tests on the buggy code…")
        return
    if agent:
        from . import agent_trace
        st.markdown("#### Agent trace")
        for event, data in events:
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
        return
    st.markdown("#### Step 2 · Retrieved code")
    retrieved = [d["retrieval"] for e, d in events if e == "retrieved"]
    if retrieved:
        show_retrieval(retrieved[-1])
    else:
        st.caption("Retrieving…")
        return
    st.markdown("#### Step 3 · Attempts")
    attempts = [d["attempt"] for e, d in events if e == "attempt"]
    for att in attempts:
        show_attempt(att)
    if not attempts:
        st.caption("Waiting for the model's first patch…")


def show_repair(res, agent: bool, file_name: str) -> None:
    """A finished repair: every step collapsed except the result."""
    from . import agent_trace
    if res.failure:
        with st.expander("Step 1 · Reproduce"):
            show_failure(res.failure)
    if res.agent_steps or (agent and res.repro_test is not None):
        with st.expander("Agent trace", expanded=True):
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
    st.markdown("#### Result")
    show_result(res, file_name)


def show_result(res, file_name: str = "nivaran.patch") -> None:
    """Final verdict box, diff, download button and totals."""
    if res.status == "pass":
        st.success("Fixed: all tests pass" + (" (via fallback pipeline)" if res.fallback
                                                else ""))
    else:
        reason = res.error or f"no attempt passed (last status: {res.status})"
        if res.agent_error and res.fallback:
            reason = f"agent: {res.agent_error}; fallback pipeline: {reason}"
        st.error(f"Not fixed — {reason}")
    if res.final_diff:
        st.code(res.final_diff, language="diff")
        st.download_button("Download .patch", res.final_diff, file_name=file_name,
                           mime="text/x-diff", key=f"dl_{res.config_name}_{file_name}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Time", f"{res.seconds:.1f}s")
    c2.metric("LLM calls", res.llm_calls)
    c3.metric("Tokens in", f"{res.tokens_in:,}")
    c4.metric("Tokens out", f"{res.tokens_out:,}")
