"""Nivaran web app.  Run:  streamlit run app/streamlit_app.py"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from components import auth, theme
from components.ui import system_status

VIEWS = Path(__file__).parent / "views"

st.set_page_config(page_title="Nivaran", page_icon="🩹", layout="wide",
                   initial_sidebar_state="expanded")
theme.apply()
auth.gate()

nav = st.navigation({
    "Nivaran": [st.Page(VIEWS / "home.py", title="Home", icon=":material/home:",
                        default=True)],
    "Workspace": [
        st.Page(VIEWS / "repair.py", title="Repair", icon=":material/build:"),
        st.Page(VIEWS / "compare.py", title="Compare", icon=":material/compare_arrows:"),
        st.Page(VIEWS / "results.py", title="Results", icon=":material/bar_chart:"),
        st.Page(VIEWS / "history.py", title="History", icon=":material/history:"),
    ],
})

s = system_status()
st.sidebar.html(
    "<div class='nv-status'>"
    f"{theme.dot(s['llm_ok'])}Ollama {'online' if s['llm_ok'] else 'offline'} · "
    f"{theme.esc(s['model'])}<br>"
    f"{theme.dot(s['docker'])}Docker sandbox {'ready' if s['docker'] else 'not running'}<br>"
    f"{theme.dot(s['api'] or None)}API model {'available' if s['api'] else 'no key set'}"
    "</div>")
nav.run()
