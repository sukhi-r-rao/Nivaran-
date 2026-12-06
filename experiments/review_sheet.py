"""Manual correctness review (spec 11.13).

    python -m experiments.review_sheet export   # write/refresh results/reviews/review.csv
    python -m experiments.review_sheet import   # validate the filled CSV -> labels.json

One row per unique (bug_id, final_diff) among passing results. auto_label is 'correct'
when the patched function's ast.dump equals the gold function's. Labels already filled
in are kept when the sheet is exported again.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import sys
from functools import lru_cache
from pathlib import Path

from nivaran import config
from nivaran.datasets import load_dataset
from nivaran.logging import read_all_logs
from nivaran.patching.apply import apply_unified_diff

REVIEW_DIR = config.RESULTS_DIR / "reviews"
REVIEW_CSV = REVIEW_DIR / "review.csv"
LABELS_JSON = REVIEW_DIR / "labels.json"
COLUMNS = ["review_id", "bug_id", "configs", "gold_diff", "patch_diff", "auto_label",
           "label", "note"]
VALID = ("correct", "overfitted", "unsure")


def review_id(bug_id: str, diff: str) -> str:
    """Stable id of one (bug, patch) pair."""
    return hashlib.sha1(f"{bug_id}\0{diff}".encode()).hexdigest()[:12]


@lru_cache(maxsize=8)
def _bugs(dataset: str) -> dict:
    try:
        return {b.bug_id: b for b in load_dataset(dataset, verified_only=False)}
    except Exception:
        return {}


def function_dump(src: str, qualname: str | None) -> str | None:
    """ast.dump of a function or Class.method in src (None if absent)."""
    if not qualname:
        return None
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    parts = qualname.split(".")
    body = tree.body
    for i, name in enumerate(parts):
        node = next((n for n in body if isinstance(
            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name), None)
        if node is None:
            return None
        if i == len(parts) - 1:
            return ast.dump(node, include_attributes=False)
        body = node.body
    return None


def auto_label(bug, rec: dict) -> str:
    """'correct' when the patched function equals the gold function (ignoring format)."""
    if bug is None or not bug.fixed_src or (rec.get("target") or "").split("::")[0] != \
            bug.buggy_file:
        return ""
    try:
        patched = apply_unified_diff(bug.buggy_src, rec["final_diff"])
    except ValueError:
        return ""
    qn = bug.buggy_function
    a, b = function_dump(patched, qn), function_dump(bug.fixed_src, qn)
    return "correct" if a is not None and a == b else ""


def read_sheet(path: Path = REVIEW_CSV) -> dict[str, dict]:
    """Existing rows by review_id."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {row["review_id"]: row for row in csv.DictReader(f)}


def export(logs: dict[str, list[dict]] | None = None, path: Path = REVIEW_CSV) -> int:
    """Write the review sheet; returns the number of rows."""
    logs = logs if logs is not None else read_all_logs()
    old = read_sheet(path)
    rows: dict[str, dict] = {}
    for cfg_name, recs in logs.items():
        for r in recs:
            if r.get("status") != "pass" or not r.get("final_diff"):
                continue
            rid = review_id(r["bug_id"], r["final_diff"])
            if rid in rows:
                rows[rid]["_configs"].add(cfg_name)
                continue
            bug = _bugs(r.get("dataset") or r["bug_id"].split("/")[0]).get(r["bug_id"])
            prev = old.get(rid, {})
            rows[rid] = {"review_id": rid, "bug_id": r["bug_id"], "_configs": {cfg_name},
                         "gold_diff": bug.gold_diff if bug else "",
                         "patch_diff": r["final_diff"], "auto_label": auto_label(bug, r),
                         "label": prev.get("label", ""), "note": prev.get("note", "")}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        for row in sorted(rows.values(), key=lambda x: (x["bug_id"], x["review_id"])):
            row["configs"] = ";".join(sorted(row.pop("_configs")))
            if not row["label"] and row["auto_label"] == "correct":
                row["label"] = "correct"
            w.writerow(row)
    return len(rows)


def import_labels(path: Path = REVIEW_CSV, out: Path = LABELS_JSON) -> tuple[int, list[str]]:
    """Validate the filled sheet and write labels.json; returns (labelled, problems)."""
    problems, labels = [], {}
    for rid, row in read_sheet(path).items():
        lab = (row.get("label") or "").strip().lower()
        if lab not in ("correct", "overfitted"):
            problems.append(f"{rid} {row['bug_id']}: label is {lab or 'empty'!r}; every row "
                            "must end as correct or overfitted")
            continue
        labels[f"{row['bug_id']}\0{row['patch_diff']}"] = lab
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(labels, indent=1), encoding="utf-8")
    return len(labels), problems


def load_labels(path: Path = LABELS_JSON) -> dict[tuple[str, str], str]:
    """{(bug_id, final_diff): label}; falls back to the CSV if labels.json is missing."""
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        return {tuple(k.split("\0", 1)): v for k, v in raw.items()}
    return {(r["bug_id"], r["patch_diff"]): r["label"] for r in read_sheet().values()
            if r.get("label") in ("correct", "overfitted")}


def differential_check(gold_fn, patched_fn, inputs: list[tuple]) -> list[tuple]:
    """Call gold and patched function on each input; return the inputs where they differ.

    Use it for 'unsure' rows with at least 20 inputs.
    """
    diffs = []
    for args in inputs:
        try:
            g = ("ok", gold_fn(*args))
        except Exception as e:
            g = ("exc", type(e).__name__)
        try:
            p = ("ok", patched_fn(*args))
        except Exception as e:
            p = ("exc", type(e).__name__)
        if g != p:
            diffs.append((args, g, p))
    return diffs


def main(argv: list[str] | None = None) -> None:
    cmd = (argv or sys.argv[1:] or ["export"])[0]
    if cmd == "export":
        print(f"{export()} patches to review -> {REVIEW_CSV}")
    elif cmd == "import":
        n, problems = import_labels()
        print(f"{n} labelled rows -> {LABELS_JSON}")
        for p in problems:
            print("  TODO", p)
    else:
        sys.exit("usage: python -m experiments.review_sheet export|import")


if __name__ == "__main__":
    main()
