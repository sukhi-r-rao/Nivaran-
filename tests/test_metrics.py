"""Every metric formula on a small hand-made log, including McNemar."""

import pytest
from scipy.stats import binomtest

from experiments import metrics


def rec(bug, status, diff="", target=None, error=None, retrieval=None, **kw):
    return {"bug_id": bug, "status": status, "final_diff": diff, "target": target,
            "error": error, "retrieval": retrieval, "buggy_function": "f",
            "buggy_file": "m.py", "buggy_range": [10, 19], "llm_calls": kw.get("calls", 1),
            "tokens_in": 100, "tokens_out": 10, "seconds": kw.get("sec", 2.0),
            "agent_steps": kw.get("steps", []), "fallback": kw.get("fallback", False),
            "config": {"mode": kw.get("mode", "pipeline")}, "repro_test": kw.get("repro"),
            "reviewer": kw.get("reviewer")}


def ret(*names, method="hybrid"):
    return {"method": method, "chunks": [
        {"chunk": {"qualname": n, "file": "m.py", "kind": "function", "start_line": 1,
                   "end_line": 2}} for n in names]}


LOG = [
    rec("b1", "pass", "d1", "m.py::f", retrieval=ret("f", "g")),
    rec("b2", "pass", "d2", "m.py::f", retrieval=ret("g", "f")),
    rec("b3", "fail", "d3", "m.py::g", retrieval=ret("g")),
    rec("b4", "fail", "", None, error="no valid patch", retrieval=ret("h")),
    rec("b5", "error", "", error="bug not reproduced"),
    rec("b6", "fail", "d6", "m.py::f", retrieval=ret("f"), sec=4.0, calls=3),
]
LABELS = {("b1", "d1"): "correct", ("b2", "d2"): "overfitted"}


def test_rates_and_exclusions():
    m = metrics.config_metrics(LOG, LABELS)
    assert m["N"] == 5 and m["setup_errors"] == 1
    assert m["plausible"] == 2 and m["plausible_rate"] == 0.4
    assert m["correct"] == 1 and m["correct_rate"] == 0.2
    assert m["overfitting_rate"] == 0.5
    assert m["recall@1"] == pytest.approx(2 / 5) and m["recall@5"] == pytest.approx(3 / 5)
    assert m["llm_calls_mean"] == 1.4 and m["llm_calls_median"] == 1.0
    assert m["seconds_mean"] == 2.4


def test_overfitting_na_when_no_plausible():
    m = metrics.config_metrics([rec("x", "fail", "d", "m.py::f")], {})
    assert m["overfitting_rate"] == "n/a"


def test_failure_labels():
    labs = [metrics.failure_label(r, LABELS) for r in LOG]
    assert labs == [None, "overfitted", "wrong_location", "no_valid_patch", "setup_error",
                    "wrong_fix"]
    counts = metrics.failure_counts(LOG, LABELS)
    assert counts["wrong_fix"] == 1 and counts["unreviewed"] == 0


def test_window_recall_needs_half_overlap():
    win = {"method": "plain_rag", "chunks": [{"chunk": {"qualname": "lines 1-14",
           "file": "m.py", "kind": "window", "start_line": 1, "end_line": 13}}]}
    assert metrics.recall_hit(rec("w", "fail", retrieval=win), 5) is False  # 4 of 10 lines
    win["chunks"][0]["chunk"]["end_line"] = 14
    assert metrics.recall_hit(rec("w", "fail", retrieval=win), 5) is True   # 5 of 10 lines


def test_agent_metrics():
    steps = [{"valid": True}, {"valid": False}, {"valid": True}, {"valid": True}]
    log = [rec("a", "pass", "d", "m.py::f", steps=steps[:2], mode="agent_plus", repro="t",
               reviewer={"verdict": "approve", "rejects": 1}),
           rec("b", "pass", "e", "m.py::f", steps=steps[2:], mode="agent_plus",
               fallback=True, reviewer={"verdict": "approve", "rejects": 0})]
    m = metrics.config_metrics(log, {("a", "d"): "correct", ("b", "e"): "correct"})
    assert m["steps_mean"] == 2 and m["valid_call_rate"] == 0.75
    assert m["fallback_rate"] == 0.5 and m["repro_kept_rate"] == 0.5
    assert m["reviewer_reject_rate"] == 0.5
    assert m["correct_rate_no_fallback"] == 0.5


def test_mcnemar():
    a = [rec(f"b{i}", "pass", f"d{i}") for i in range(6)]
    b = [rec(f"b{i}", "pass" if i < 1 else "fail", f"d{i}") for i in range(6)]
    labels = {(f"b{i}", f"d{i}"): "correct" for i in range(6)}
    out = metrics.mcnemar(a, b, labels)
    assert (out["n"], out["b"], out["c"]) == (6, 5, 0)
    assert out["p"] == pytest.approx(binomtest(0, 5, 0.5).pvalue, abs=1e-6)
    assert metrics.mcnemar(a, a, labels)["p"] == 1.0
