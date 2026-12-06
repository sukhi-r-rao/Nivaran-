"""Report tables/charts and the manual-review sheet, on a small synthetic log."""

import csv

from experiments import report, review_sheet
from nivaran.datasets.base import Bug


def rec(bug, status, diff="", target=None, retrieval=None, mode="pipeline", retriever="hybrid"):
    return {"bug_id": bug, "dataset": "quixbugs", "status": status, "final_diff": diff,
            "target": target, "error": None, "retrieval": retrieval, "buggy_function": "f",
            "buggy_file": "m.py", "buggy_range": [1, 2], "llm_calls": 1, "tokens_in": 100,
            "tokens_out": 10, "seconds": 2.0, "agent_steps": [], "fallback": False,
            "config": {"mode": mode, "retriever": retriever}, "repro_test": None,
            "reviewer": None}


def ret(*names):
    return {"method": "hybrid", "chunks": [
        {"chunk": {"qualname": n, "file": "m.py", "kind": "function", "start_line": 1,
                   "end_line": 2}} for n in names]}


LOGS = {
    "quixbugs_b3_local": [rec("quixbugs/a", "pass", "d1", "m.py::f", ret("f")),
                          rec("quixbugs/b", "fail", "d2", "m.py::g", ret("g", "f"))],
    "quixbugs_b4-3_local": [rec("quixbugs/a", "pass", "d1", "m.py::f", ret("f")),
                            rec("quixbugs/b", "pass", "d3", "m.py::f", ret("f"))],
}
LABELS = {("quixbugs/a", "d1"): "correct", ("quixbugs/b", "d3"): "overfitted"}


def test_parse_name():
    assert report.parse_name("planted_b4-3_local") == ("planted", "b4-3", "local")
    assert report.parse_name("odd") == ("odd", "odd", "")


def test_build_tables():
    t = report.build_tables(LOGS, LABELS)
    m = t["metrics"].set_index("config")
    assert m.loc["quixbugs_b4-3_local", "plausible_rate"] == 1.0
    assert m.loc["quixbugs_b3_local", "correct_rate"] == 0.5
    assert set(t["recall"]["config"]) == set(LOGS)
    assert list(t["mcnemar"].columns) == ["dataset", "A", "B", "n", "b", "c", "p"]


def test_main_writes_csvs_and_charts(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "METRICS_DIR", tmp_path / "metrics")
    monkeypatch.setattr(report, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(report, "read_all_logs", lambda: LOGS)
    monkeypatch.setattr(report, "load_labels", lambda: LABELS)
    report.main()
    assert {p.name for p in (tmp_path / "metrics").iterdir()} == {
        "metrics.csv", "recall.csv", "mcnemar.csv", "failures.csv"}
    charts = {p.name for p in (tmp_path / "charts").iterdir()}
    assert len(charts) == 5 and all(n.endswith(".png") for n in charts)


def test_charts_with_no_data(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "METRICS_DIR", tmp_path / "metrics")
    monkeypatch.setattr(report, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(report, "read_all_logs", lambda: {})
    monkeypatch.setattr(report, "load_labels", lambda: {})
    report.main()
    assert len(list((tmp_path / "charts").glob("*.png"))) == 5


BUGGY = "def f(x):\n    return x - 1\n\n\ndef g():\n    return 0\n"
FIXED = "def f(x):\n    return x + 1\n\n\ndef g():\n    return 0\n"
GOOD = "--- a/m.py\n+++ b/m.py\n@@ -1,2 +1,2 @@\n def f(x):\n-    return x - 1\n+    return x + 1\n"
ODD = "--- a/m.py\n+++ b/m.py\n@@ -1,2 +1,2 @@\n def f(x):\n-    return x - 1\n+    return 1 + x\n"


def fake_bug(tmp_path):
    return Bug(bug_id="quixbugs/f", dataset="quixbugs", project_dir=tmp_path,
               buggy_file="m.py", buggy_src=BUGGY, fixed_src=FIXED, test_cmd=[],
               description="", buggy_function="f")


def test_function_dump_and_auto_label(tmp_path):
    assert review_sheet.function_dump(FIXED, "f") != review_sheet.function_dump(BUGGY, "f")
    assert review_sheet.function_dump(FIXED, "missing") is None
    assert review_sheet.function_dump("def (", "f") is None
    bug = fake_bug(tmp_path)
    assert review_sheet.auto_label(bug, {"target": "m.py::f", "final_diff": GOOD}) == "correct"
    assert review_sheet.auto_label(bug, {"target": "m.py::f", "final_diff": ODD}) == ""
    assert review_sheet.auto_label(bug, {"target": "other.py::f", "final_diff": GOOD}) == ""


def test_export_import_roundtrip(tmp_path, monkeypatch):
    bug = fake_bug(tmp_path)
    monkeypatch.setattr(review_sheet, "_bugs", lambda ds: {bug.bug_id: bug})
    logs = {"quixbugs_b3_local": [{**rec(bug.bug_id, "pass", GOOD, "m.py::f")},
                                  {**rec(bug.bug_id, "pass", ODD, "m.py::f")},
                                  {**rec(bug.bug_id, "fail", "x", "m.py::f")}],
            "quixbugs_b4-3_local": [{**rec(bug.bug_id, "pass", GOOD, "m.py::f")}]}
    sheet, labels = tmp_path / "review.csv", tmp_path / "labels.json"
    assert review_sheet.export(logs, sheet) == 2  # same patch twice -> one row
    rows = list(csv.DictReader(sheet.open(encoding="utf-8")))
    good = next(r for r in rows if r["patch_diff"] == GOOD)
    assert good["label"] == "correct" and good["configs"] == \
        "quixbugs_b3_local;quixbugs_b4-3_local"
    n, problems = review_sheet.import_labels(sheet, labels)
    assert n == 1 and len(problems) == 1  # the ODD row is still unlabelled

    # a human label survives a re-export
    rows = list(csv.DictReader(sheet.open(encoding="utf-8")))
    for r in rows:
        if r["patch_diff"] == ODD:
            r["label"] = "overfitted"
    with sheet.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, review_sheet.COLUMNS)
        w.writeheader()
        w.writerows(rows)
    review_sheet.export(logs, sheet)
    assert review_sheet.import_labels(sheet, labels) == (2, [])
    loaded = review_sheet.load_labels(labels)
    assert loaded[(bug.bug_id, ODD)] == "overfitted"


def test_differential_check():
    diffs = review_sheet.differential_check(lambda x: x + 1, lambda x: 1 + x if x else 0,
                                            [(0,), (1,), (2,)])
    assert [d[0] for d in diffs] == [(0,)]
    assert review_sheet.differential_check(lambda: 1 / 0, lambda: 1 / 0, [()]) == []
