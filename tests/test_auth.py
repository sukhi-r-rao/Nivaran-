"""Web-app login gate (Streamlit AppTest, no browser)."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

from components.auth import check_password  # noqa: E402

PAGE = """
import streamlit as st
from components import auth
auth.gate()
st.write("SECRET PAGE")
"""


def page(monkeypatch, password=None, address="localhost"):
    if password is None:
        monkeypatch.delenv("NIVARAN_APP_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("NIVARAN_APP_PASSWORD", password)
    monkeypatch.chdir(APP_DIR)
    at = AppTest.from_string(PAGE, default_timeout=30)
    at.session_state  # noqa: B018 - touch to create state
    monkeypatch.setattr("streamlit.get_option",
                        lambda k, _orig=__import__("streamlit").get_option:
                        address if k == "server.address" else _orig(k))
    return at.run()


def texts(at):
    return " ".join(m.value for m in at.markdown)


def test_check_password():
    assert check_password("s3cret", "s3cret")
    assert not check_password("S3cret", "s3cret")
    assert not check_password("", "s3cret")


def test_no_password_on_localhost_is_open(monkeypatch):
    at = page(monkeypatch)
    assert "SECRET PAGE" in texts(at)


def test_no_password_on_network_address_is_refused(monkeypatch):
    at = page(monkeypatch, address="0.0.0.0")
    assert "SECRET PAGE" not in texts(at)
    assert "without a password" in at.error[0].value


@pytest.mark.parametrize("attempt, ok", [("s3cret", True), ("nope", False)])
def test_password_gate(monkeypatch, attempt, ok):
    at = page(monkeypatch, password="s3cret")
    assert "SECRET PAGE" not in texts(at)
    at.text_input[0].input(attempt)
    at.button[0].click().run()
    assert ("SECRET PAGE" in texts(at)) is ok
    if not ok:
        assert at.error[0].value == "Wrong password."
