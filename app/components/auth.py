"""Login gate for the web app.

- NIVARAN_APP_PASSWORD set: every page asks for it (constant-time comparison, growing
  delay after failed attempts, logout button).
- Not set: the app only serves on localhost; on any other address it refuses to start,
  so it is never exposed to a network without a password.
"""

from __future__ import annotations

import hashlib
import hmac
import time

import streamlit as st

from .ui import ROOT  # noqa: F401 - puts the repo root on sys.path

# isort: split
from nivaran import config

LOCAL_ADDRESSES = {"", "localhost", "127.0.0.1", "::1"}
FREE_ATTEMPTS = 3


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def check_password(candidate: str, password: str) -> bool:
    """Constant-time comparison of a login attempt with the configured password."""
    return hmac.compare_digest(_digest(candidate), _digest(password))


def gate() -> None:
    """Stop the page unless the visitor may use the app."""
    password = config.app_password()
    if password is None:
        address = str(st.get_option("server.address") or "")
        if address not in LOCAL_ADDRESSES:
            st.error("Nivaran is served on a network address without a password. Set "
                     "NIVARAN_APP_PASSWORD and restart, or serve on localhost only.")
            st.stop()
        return
    if st.session_state.get("nv_auth"):
        if st.sidebar.button("Log out", icon=":material/logout:"):
            st.session_state["nv_auth"] = False
            st.rerun()
        return
    st.title("Nivaran")
    with st.form("login"):
        attempt = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in", type="primary")
    if submitted:
        failures = st.session_state.get("nv_failures", 0)
        if failures >= FREE_ATTEMPTS:  # slow down guessing
            time.sleep(min(2 ** (failures - FREE_ATTEMPTS + 1), 30))
        if check_password(attempt, password):
            st.session_state["nv_auth"] = True
            st.session_state["nv_failures"] = 0
            st.rerun()
        st.session_state["nv_failures"] = failures + 1
        st.error("Wrong password.")
    st.stop()
