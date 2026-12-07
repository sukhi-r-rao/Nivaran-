"""scripts/build_site_data.py: the landing page's data file."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("build_site_data",
                                               ROOT / "scripts" / "build_site_data.py")
bsd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bsd)


def rec(bug="quixbugs/gcd", status="pass", config="quixbugs_b3_local", **kw):
    base = {"bug_id": bug, "config_name": config, "status": status,
            "final_diff": "--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-a\n+b\n" if status == "pass"
            else "", "attempts": [], "agent_steps": [], "retrieval": None,
            "repro_test": None, "reviewer": None, "fallback": False, "seconds": 12.4,
            "error": None if status != "error" else "no valid patch", "target": None,
            "failure": {"status": "fail", "passed": 1, "failed": 2, "errors": 0,
                        "first_failure": "boom"},
            "buggy_function": bug.split("/")[1], "buggy_file": "f.py", "buggy_range": [1, 3],
            "config": {"mode": "pipeline"}, "timestamp": "2026-12-07T10:00:00"}
    base.update(kw)
    return base


def test_clean_strips_colour_paths_and_noise():
    raw = ("\x1b[32mok\x1b[0m #x1B[31mred#x1B[0m\n"
           "C:\\Users\\Someone\\proj\\.venv\\Lib\\plugin.py:306: PytestDeprecationWarning: x\n"
           "  warnings.warn(Thing)\n\n"
           "/home/someone/work/repo/a.py:3: AssertionError")
    out = bsd.clean(raw)
    assert "\x1b" not in out and "#x1B" not in out
    assert "Someone" not in out and "someone" not in out
    assert "PytestDeprecationWarning" not in out
    assert out.startswith("ok red")
    assert "…/a.py:3: AssertionError" in out


def test_clean_cuts_long_text():
    assert len(bsd.clean("x" * 5000, 100)) == 100
    assert bsd.clean(None) == ""


def test_diffstat_and_files():
    d = "--- a/p/x.py\n+++ b/p/x.py\n@@ -1,2 +1,2 @@\n-a\n+b\n+c\n ctx\n"
    assert bsd.diffstat(d) == {"add": 2, "del": 1}
    assert bsd.patched_files(d) == ["p/x.py"]


@pytest.mark.parametrize("b,c,p", [(0, 0, 1.0), (2, 1, 1.0), (10, 0, 0.001953), (6, 1, 0.125)])
def test_mcnemar_exact(b, c, p):
    assert bsd.mcnemar_exact(b, c) == pytest.approx(p, abs=1e-6)


def test_setup_metrics_states():
    assert bsd.setup_metrics([], 40, {}, has_config=False) == {"status": "not-applicable"}
    assert bsd.setup_metrics([], 40, {}, has_config=True)["status"] == "not-run"
    running = bsd.setup_metrics([rec()], 40, {}, True)
    assert running["status"] == "running" and running["plausible_rate"] is None
    recs = [rec(bug=f"quixbugs/b{i}", status="pass" if i < 3 else "fail") for i in range(12)]
    done = bsd.setup_metrics(recs, 12, {}, True)
    assert done["status"] == "done" and done["plausible_rate"] == pytest.approx(0.25)
    assert done["correct_rate"] is None and done["unreviewed"] == 3  # not reviewed yet
    labels = {(r["bug_id"], r["final_diff"]): "correct" for r in recs[:2]}
    labels[(recs[2]["bug_id"], recs[2]["final_diff"])] = "overfitted"
    reviewed = bsd.setup_metrics(recs, 12, labels, True)
    assert reviewed["correct"] == 2 and reviewed["correct_rate"] == pytest.approx(2 / 12, abs=1e-4)


def test_too_few_bugs_show_no_rate():
    recs = [rec(bug=f"planted/b{i}") for i in range(5)]
    assert bsd.setup_metrics(recs, 5, {}, True)["plausible_rate"] is None


def test_replay_steps_order_and_content():
    r = rec(retrieval={"method": "hybrid", "chunks": [
        {"chunk": {"qualname": "gcd", "file": "f.py", "start_line": 1, "end_line": 3,
                   "kind": "function"}, "score": 0.03, "sources": ["bm25"]}]},
        agent_steps=[{"tool": "search_code", "args": {"query": "gcd"}, "valid": True,
                      "thought": "look", "observation": "1. f.py"}],
        attempts=[{"index": 0, "target": "f.py::gcd", "diff": "d", "parse_error": None,
                   "response": {"text": "```python\n```"},
                   "test": {"status": "fail", "passed": 0, "failed": 1, "errors": 0,
                            "first_failure": "E"}},
                  {"index": 1, "target": "f.py::gcd", "diff": "d2", "parse_error": None,
                   "response": {"text": "x"}, "test": {"status": "pass", "passed": 3,
                                                       "failed": 0, "errors": 0}}],
        reviewer={"verdict": "approve", "reason": "fine"})
    steps = bsd.replay_steps(r)
    assert [s["kind"] for s in steps] == ["reproduce", "rank", "tool", "attempt", "attempt",
                                          "review", "verdict"]
    assert steps[1]["suspects"][0]["culprit"] is True
    assert steps[3]["ok"] is False and steps[4]["ok"] is True
    assert steps[-1]["kept"] is True and steps[-1]["diff"]


def test_replay_without_retrieval_is_context_step():
    steps = bsd.replay_steps(rec(status="fail"))
    assert steps[1] == {"kind": "context", "method": "none", "files": []}
    assert steps[-1]["kept"] is False and steps[-1]["diff"] == ""


def _tree(tmp_path: Path, logs: dict[str, list[dict]]) -> Path:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "quixbugs_verified.txt").write_text(
        "\n".join(f"quixbugs/b{i}" for i in range(12)) + "\n")
    cfg = tmp_path / "experiments" / "configs"
    cfg.mkdir(parents=True)
    for name in ("quixbugs_b3_local", "quixbugs_b4-3_local"):
        (cfg / f"{name}.yaml").write_text("name: x\n")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="n"\nversion="9.9"\nrequires-python=">=3.10"\nlicense={text="MIT"}\n')
    out = tmp_path / "results" / "logs"
    out.mkdir(parents=True)
    for name, recs in logs.items():
        (out / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return tmp_path


def test_build_end_to_end(tmp_path):
    b3 = [rec(bug=f"quixbugs/b{i}", status="pass" if i < 6 else "fail") for i in range(12)]
    b4 = [rec(bug=f"quixbugs/b{i}", status="pass" if i < 9 else "fail",
              config="quixbugs_b4-3_local") for i in range(12)]
    root = _tree(tmp_path, {"quixbugs_b3_local": b3, "quixbugs_b4-3_local": b4})
    data = bsd.build(root=root, offline=True)
    q = data["results"]["quixbugs"]
    assert q["B0"] == {"status": "not-applicable"}
    assert q["B3"]["plausible_rate"] == 0.5 and q["B4"]["plausible_rate"] == 0.75
    assert q["B5"]["status"] == "not-applicable"  # no config file in this tree
    assert data["datasets"]["quixbugs"]["count"] == 12
    assert data["datasets"]["planted"]["count"] is None  # missing -> pending, never 0
    mc = data["mcnemar"]["quixbugs"]
    assert mc == [{"a": "B4", "b": "B3", "outcome": "plausible", "n": 12, "a_only": 3,
                   "b_only": 0, "p": 0.25}]
    assert data["repo"]["stars"] is None and data["project"]["python_min"] == "3.10"
    slots = {r["slot"] for r in data["runs"]} - {None}
    assert "nopatch" in slots and "gcd" not in slots
    assert {p["slot"] for p in data["pending_runs"]} >= {"gcd", "agent", "planted"}
    json.dumps(data)  # serialisable


def test_main_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(bsd, "build", lambda offline=False: {
        "runs": [], "pending_runs": [], "results": {"quixbugs": {"B0": {"status": "done"}}}})
    out = tmp_path / "web" / "site.json"
    monkeypatch.setattr(bsd, "ROOT", tmp_path)
    assert bsd.main(["--out", str(out), "--offline"]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["runs"] == []
