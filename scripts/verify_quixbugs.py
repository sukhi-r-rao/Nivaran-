"""Day 1-2 check: every buggy program must fail its tests and every fix must pass.

Only bugs that pass this check go into the experiments. Writes
results/quixbugs_verified.csv and data/quixbugs_verified.txt (the usable bug list).
"""

import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nivaran import config
from nivaran.datasets import quixbugs
from nivaran.runner import FAIL, PASS, TIMEOUT, run_tests


def check(bug):
    buggy = run_tests(bug)                    # original buggy file
    fixed = run_tests(bug, bug.fixed_src)     # developer fix applied like a patch
    usable = buggy.status in (FAIL, TIMEOUT) and fixed.status == PASS
    return bug, buggy, fixed, usable


def main() -> None:
    bugs = quixbugs.load(verified_only=False)
    print(f"Loaded {len(bugs)} QuixBugs Python bugs; running tests...")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(check, bugs))

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = config.RESULTS_DIR / "quixbugs_verified.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bug_id", "buggy_function", "buggy_status", "buggy_passed", "buggy_failed",
                    "fixed_status", "fixed_passed", "fixed_failed", "fixed_seconds", "usable"])
        for bug, b, x, ok in rows:
            w.writerow([bug.bug_id, bug.buggy_function, b.status, b.passed, b.failed + b.errors,
                        x.status, x.passed, x.failed + x.errors, x.duration_s, ok])

    usable = [bug.bug_id for bug, *_, ok in rows if ok]
    (config.DATA_DIR / "quixbugs_verified.txt").write_text("\n".join(usable) + "\n",
                                                           encoding="utf-8")

    for bug, b, x, ok in rows:
        mark = "OK " if ok else "BAD"
        print(f"{mark} {bug.bug_id:42s} buggy={b.status:7s} fixed={x.status:7s} ({x.duration_s}s)")
    print(f"\nUsable bugs: {len(usable)}/{len(rows)}  ->  {out}")


if __name__ == "__main__":
    main()
