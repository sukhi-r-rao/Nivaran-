"""Check every planted bug: its test fails with the bug and passes without it.

Applies each bug_diff in data/planted/bugs.yaml to a fresh copy of the clean commit,
runs the bug's tests on the buggy copy and with the clean file, and writes
data/planted_verified.txt and results/planted_verified.csv.

Also reports localization difficulty: whether BM25 search with the description finds the
buggy function in the top 5, and whether a test's name gives the function away (leak).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nivaran import config
from nivaran.datasets import planted
from nivaran.indexing.cache import get_or_build_index
from nivaran.runner import FAIL, PASS, TIMEOUT, run_tests


def name_leaks(function: str, tests: list[str]) -> bool:
    """True when a test id contains the buggy function's name (minus leading underscores)."""
    name = function.rsplit(".", 1)[-1].lstrip("_").lower()
    return any(name in t.rsplit("::", 1)[-1].lower() for t in tests)


def main() -> None:
    specs = planted.read_specs()
    if not specs:
        print(f"No bugs in {planted.BUGS_YAML}. Add entries (see the spec, section 11.2.3).")
        return
    rows, usable, top5, leaks = [], [], 0, 0
    for spec in specs:
        try:
            planted.materialize(spec, force=True)
            bug = planted.to_bug(spec)
        except Exception as e:
            print(f"BAD {spec.get('bug_id')}: {e}")
            rows.append([spec.get("bug_id"), "setup_error", "", "", False, ""])
            continue
        buggy = run_tests(bug)
        fixed = run_tests(bug, bug.fixed_src)
        ok = buggy.status in (FAIL, TIMEOUT) and fixed.status == PASS
        idx = get_or_build_index(bug.project_dir)
        hits = [h.chunk.qualname for h in idx.bm25.search(bug.description, 5)]
        found = bug.buggy_function in hits
        top5 += found
        leak = name_leaks(bug.buggy_function, bug.test_cmd)
        leaks += leak
        rows.append([bug.bug_id, buggy.status, fixed.status, fixed.duration_s, ok, found, leak])
        if ok:
            usable.append(bug.bug_id)
        print(f"{'OK ' if ok else 'BAD'} {bug.bug_id:36s} buggy={buggy.status:7s} "
              f"fixed={fixed.status:7s} bm25_top5={found} test_name_leak={leak}")
    (config.DATA_DIR / "planted_verified.txt").write_text(
        "\n".join(usable) + ("\n" if usable else ""), encoding="utf-8")
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with (config.RESULTS_DIR / "planted_verified.csv").open("w", newline="",
                                                            encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bug_id", "buggy_status", "fixed_status", "fixed_seconds", "usable",
                    "bm25_description_top5", "test_name_leak"])
        w.writerows(rows)
    print(f"\nUsable planted bugs: {len(usable)}/{len(specs)}")
    print(f"Description-only BM25 search finds the buggy function in the top 5 for "
          f"{top5}/{len(specs)} bugs.")
    print(f"A failing test's name contains the buggy function's name for {leaks}/{len(specs)}.")


if __name__ == "__main__":
    main()
