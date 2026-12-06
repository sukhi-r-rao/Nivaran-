"""Render the Debug Agent's steps as a live timeline."""

from __future__ import annotations

import json

import streamlit as st

ICONS = {"search_code": "🔍", "read_function": "📖", "run_tests": "🧪", "run_snippet": "▶️",
         "write_patch": "🩹", "finish": "🏁", "": "⚠️"}
LABELS = {"search_code": "search", "read_function": "read", "run_tests": "run tests",
          "run_snippet": "snippet", "write_patch": "patch", "finish": "finish",
          "": "invalid answer"}


def _get(step, key, default=None):
    return step.get(key, default) if isinstance(step, dict) else getattr(step, key, default)


def step_outcome(step) -> str:
    """Short outcome tag for a step, from its observation."""
    obs = _get(step, "observation", "") or ""
    if obs.startswith("Error"):
        return "error"
    if _get(step, "tool") == "run_tests":
        first = obs.splitlines()[0] if obs else ""
        return first.replace("status: ", "tests ")
    if obs.startswith("Reviewer rejected"):
        return "reviewer rejected"
    if "Reviewer verdict" in obs:
        return "reviewer " + obs.split("Reviewer verdict: ")[1].split(".")[0]
    return ""


def render_step(step) -> None:
    """One timeline row: icon, tool, thought, and an expander with input/output."""
    tool = _get(step, "tool", "") or ""
    icon, label = ICONS.get(tool, "•"), LABELS.get(tool, tool)
    outcome = step_outcome(step)
    idx = _get(step, "index", 0) + 1
    head = f"{icon} **Step {idx} · {label}**" + (f" — `{outcome}`" if outcome else "")
    st.markdown(head)
    thought = _get(step, "thought", "")
    if thought:
        st.caption(thought)
    with st.expander("input and output", expanded=False):
        args = _get(step, "args", {}) or {}
        if tool == "write_patch" and "code" in args:
            st.code(args["code"], language="python")
        elif tool == "run_snippet" and "code" in args:
            st.code(args["code"], language="python")
        elif args:
            st.code(json.dumps(args, indent=2), language="json")
        if not _get(step, "valid", True):
            st.caption("Raw model reply:")
            st.code(_get(step, "raw", "")[:2000])
        obs = _get(step, "observation", "")
        lang = "diff" if tool == "write_patch" else None
        st.code(obs, language=lang)
        st.caption(f"tokens in/out: {_get(step, 'tokens_in', 0)}/{_get(step, 'tokens_out', 0)}"
                   f" · {_get(step, 'seconds', 0):.1f}s")


def render_repro(test: str | None, result=None, raw: str = "") -> None:
    """The test-writer's extra test (kept or not)."""
    if test:
        st.markdown("🧾 **Test-writer:** extra reproduction test kept (fails on the buggy code)")
        with st.expander("nivaran_repro_test.py"):
            st.code(test, language="python")
    else:
        st.markdown("🧾 **Test-writer:** extra test not kept (it did not fail with an "
                    "AssertionError on the buggy code); continuing without it")
        if raw:
            with st.expander("test-writer reply"):
                st.code(raw[:3000])


def render_verdict(verdict: dict | None) -> None:
    """Reviewer verdict box."""
    if not verdict:
        return
    v = verdict.get("verdict")
    text = f"**Reviewer:** {v} — {verdict.get('reason', '')}"
    if verdict.get("disagreed"):
        text += " (second reject, logged but not enforced)"
    (st.success if v == "approve" else st.warning)(text)
