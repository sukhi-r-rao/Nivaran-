"""Checks that the runner labels each kind of patch outcome correctly."""

import pytest

from nivaran.datasets import quixbugs
from nivaran.runner import ERROR, FAIL, PASS, TIMEOUT, run_tests


@pytest.fixture(scope="module")
def gcd():
    try:
        bugs = quixbugs.load()
    except FileNotFoundError as e:  # CI fetches QuixBugs first, so this never skips there
        pytest.skip(str(e))
    return next(b for b in bugs if b.bug_id == "quixbugs/gcd")


def test_buggy_fails(gcd):
    r = run_tests(gcd)
    assert r.status == FAIL
    assert r.first_failure  # error text exists for the feedback loop


def test_gold_fix_passes(gcd):
    assert run_tests(gcd, gcd.fixed_src).status == PASS


def test_syntax_error_patch_is_error(gcd):
    assert run_tests(gcd, "def gcd(a, b:\n    return a\n").status == ERROR


def test_infinite_loop_patch_times_out(gcd):
    loop = "def gcd(a, b):\n    while True:\n        pass\n"
    r = run_tests(gcd, loop, timeout_s=20, per_test_timeout_s=2)
    assert r.status == TIMEOUT
    assert r.duration_s < 20


def test_patch_does_not_touch_dataset(gcd):
    before = (gcd.project_dir / gcd.buggy_file).read_text()
    run_tests(gcd, gcd.fixed_src)
    assert (gcd.project_dir / gcd.buggy_file).read_text() == before


def test_ground_truth_location(gcd):
    assert gcd.buggy_function == "gcd"
    assert gcd.gold_diff.startswith("--- a/python_programs/gcd.py")
