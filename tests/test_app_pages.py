"""Web-app pages render without errors (Streamlit AppTest, no browser, no models)."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

from components import ui  # noqa: E402
from nivaran.jobs import JobQueue  # noqa: E402
from nivaran.types import RepairResult  # noqa: E402


@pytest.fixture
def app_env(monkeypatch, tmp_path):
    """Offline status, a private job queue, and the app folder as working directory."""
    monkeypatch.delenv("NIVARAN_APP_PASSWORD", raising=False)
    monkeypatch.chdir(APP_DIR)
    queue = JobQueue(tmp_path / "runs")
    monkeypatch.setattr(ui, "get_queue", lambda: queue)
    monkeypatch.setattr(ui, "system_status", lambda: {
        "llm_ok": False, "llm_msg": "offline", "model": "test-model", "docker": False,
        "api": False})
    monkeypatch.setattr(ui, "benchmark_bug_ids", lambda: ["quixbugs/gcd", "planted/tdom-01"])
    return queue


def run_app(path: str, **state) -> AppTest:
    """Run the app through its router, on the page at `path` (relative to app/)."""
    at = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    if path != "streamlit_app.py":
        at.switch_page(path).run()
    return at


def all_text(at: AppTest) -> str:
    parts = [m.value for m in at.markdown] + [e.value for e in at.info] + \
        [e.value for e in at.error] + [e.value for e in at.caption] + \
        [t.value for t in at.title] + [h.value for h in at.subheader]
    return " ".join(str(p) for p in parts)


def test_router_shows_home(app_env):
    at = run_app("streamlit_app.py")
    assert not at.exception
    assert "Find the bug" in " ".join(str(h.proto) for h in at.get("html"))


def test_home_counts_bugs(app_env):
    at = run_app("views/home.py")
    assert not at.exception
    html = " ".join(str(h.proto) for h in at.get("html"))
    assert "verified benchmark bugs" in html and "QuixBugs 1" in html


def test_repair_page_idle(app_env):
    at = run_app("views/repair.py")
    assert not at.exception
    assert "Run repair" in all_text(at)
    assert at.sidebar.selectbox[0].value == "quixbugs/gcd"


def test_repair_page_shows_finished_job(app_env):
    def work(emit):
        r = RepairResult("quixbugs/gcd", "app_hybrid")
        r.status, r.final_diff = "pass", "--- a/x.py\n+++ b/x.py\n"
        return r

    job = app_env.wait(app_env.submit("quixbugs/gcd", {"mode": "Pipeline"}, work).id)
    at = run_app("views/repair.py", job_id=job.id)
    assert not at.exception
    assert any("Fixed" in s.value for s in at.success)


def test_repair_page_shows_failed_job(app_env):
    job = app_env.wait(app_env.submit("quixbugs/gcd", {"mode": "Agent"},
                                      lambda emit: 1 / 0).id)
    at = run_app("views/repair.py", job_id=job.id)
    assert not at.exception
    assert "ZeroDivisionError" in all_text(at)


def test_history_empty_and_listed(app_env):
    at = run_app("views/history.py")
    assert not at.exception
    assert "No repairs yet" in all_text(at)
    app_env.wait(app_env.submit("planted/tdom-01", {"mode": "Pipeline", "model": "Local"},
                                lambda emit: {"status": "fail"}).id)
    at = run_app("views/history.py")
    assert not at.exception
    assert [m.value for m in at.metric][:2] == ["1", "0"]


def test_results_page_without_metrics(app_env, monkeypatch, tmp_path):
    monkeypatch.setattr("nivaran.config.RESULTS_DIR", tmp_path)
    at = run_app("views/results.py")
    assert not at.exception
    assert "No results yet" in all_text(at)


def test_compare_page_renders(app_env):
    at = run_app("views/compare.py")
    assert not at.exception
    assert at.selectbox[0].value == "quixbugs/gcd"
    assert {b.label for b in at.button} >= {"Load from experiment logs", "Run both now"}


def test_repair_page_shows_cancelled_job(app_env):
    import threading
    gate = threading.Event()
    first = app_env.submit("a", {}, lambda emit: gate.wait(5) and {"status": "pass"})
    second = app_env.submit("quixbugs/gcd", {"mode": "Pipeline"}, lambda emit: None)
    app_env.cancel(second.id)
    gate.set()
    app_env.wait(first.id)
    at = run_app("views/repair.py", job_id=second.id)
    assert not at.exception
    assert any("cancelled" in i.value for i in at.info)
