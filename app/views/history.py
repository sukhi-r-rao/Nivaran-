"""History page: every repair run from the app, persisted in results/app_runs/."""

from __future__ import annotations

import time

import streamlit as st

from components.theme import badge
from components.ui import get_queue


def _ago(t: float | None) -> str:
    if not t:
        return "-"
    d = time.time() - t
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{d / 60:.0f} min ago"
    if d < 86400:
        return f"{d / 3600:.0f} h ago"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


def _duration(job) -> str:
    if job.started and job.finished:
        return f"{job.finished - job.started:.0f}s"
    if job.started:
        return f"{time.time() - job.started:.0f}s (running)"
    return "-"


def _outcome(job) -> str:
    if job.result:
        return job.result.get("status", "?")
    return job.status


st.title("History")
q = get_queue()
jobs = q.list(limit=500)
if not jobs:
    st.info("No repairs yet. Run one on the Repair page.")
    st.page_link("views/repair.py", label="Go to Repair", icon=":material/build:")
    st.stop()

rows = [{"when": _ago(j.created), "bug": j.title, "mode": j.settings.get("mode", ""),
         "model": j.settings.get("model", ""), "job": j.status, "result": _outcome(j),
         "time": _duration(j), "id": j.id} for j in jobs]
c1, c2, c3 = st.columns(3)
c1.metric("Repairs", len(jobs))
c2.metric("Fixed", sum(1 for j in jobs if (j.result or {}).get("status") == "pass"))
c3.metric("Running / queued", sum(1 for j in jobs if j.active))

event = st.dataframe(rows, hide_index=True, use_container_width=True,
                     on_select="rerun", selection_mode="single-row",
                     column_config={"id": st.column_config.TextColumn("job id")})
picked = event.selection.rows
if not picked:
    st.caption("Select a row to see its details.")
    st.stop()

job = jobs[picked[0]]
st.divider()
st.markdown(f"### `{job.title}` &nbsp; {badge(_outcome(job))}", unsafe_allow_html=True)
st.caption(f"Job {job.id} · created {_ago(job.created)} · {_duration(job)}")
with st.expander("Settings"):
    st.json(job.settings)

if job.error:
    st.error(job.error)
tb = [e["text"] for e in job.events if e.get("event") == "traceback"]
if tb:
    with st.expander("Traceback"):
        st.code(tb[-1])

res = job.result or {}
if res:
    if res.get("final_diff"):
        st.code(res["final_diff"], language="diff")
        st.download_button("Download .patch", res["final_diff"],
                           file_name=f"{job.title.replace('/', '_')}.patch",
                           mime="text/x-diff", icon=":material/download:")
    elif res.get("error"):
        st.warning(res["error"])
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Time", f"{res.get('seconds', 0):.1f}s")
    m2.metric("LLM calls", res.get("llm_calls", 0))
    m3.metric("Tokens in", f"{res.get('tokens_in', 0):,}")
    m4.metric("Tokens out", f"{res.get('tokens_out', 0):,}")

steps = [e for e in job.events if e.get("event") != "traceback"]
if steps:
    with st.expander(f"Progress events ({len(steps)})"):
        t0 = job.started or job.created
        st.dataframe([{"t": f"+{e['t'] - t0:.1f}s", "event": e["event"],
                       **{k: v for k, v in e.items() if k not in ("t", "event")}}
                      for e in steps], hide_index=True, use_container_width=True)

b1, b2 = st.columns(2)
if q.result_object(job.id) is not None and b1.button("Open full view in Repair",
                                                      icon=":material/open_in_new:"):
    st.session_state["job_id"] = job.id
    st.switch_page("views/repair.py")
if job.active:
    if b2.button("Cancel", icon=":material/cancel:", disabled=q.cancel_requested(job.id)):
        q.cancel(job.id)
        st.rerun()
elif b2.button("Delete from history", icon=":material/delete:"):
    q.delete(job.id)
    st.rerun()
