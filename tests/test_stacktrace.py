"""Stack-trace parsing and mapping to chunks."""

from nivaran.indexing.chunker import chunk_project
from nivaran.retrieval.stacktrace import parse_frames, trace_ranking
from nivaran.runner import TestResult


def _failure(text):
    return TestResult("fail", 0, 1, 0, 0, 0.1, text, "")


def test_parses_standard_traceback():
    tb = ('Traceback (most recent call last):\n'
          '  File "/x/proj/tests/test_api.py", line 4, in test_total\n'
          '  File "/x/proj/calc/api.py", line 7, in total\n'
          '  File "/x/proj/calc/ops.py", line 2, in add\n'
          'ValueError: bad')
    frames = parse_frames(tb)
    assert [f.func for f in frames] == ["test_total", "total", "add"]
    assert frames[2].line == 2


def test_parses_pytest_short_format():
    text = "tests/test_api.py:5: in test_total\ncalc/api.py:7: in total\ncalc/ops.py:2: in add"
    frames = parse_frames(text)
    assert [(f.file, f.line, f.func) for f in frames][-1] == ("calc/ops.py", 2, "add")


def test_innermost_first_ignores_tests_and_site_packages(calc_bug):
    root = calc_bug.project_dir
    tb = (f'  File "{root / "tests" / "test_api.py"}", line 5, in test_total\n'
          f'  File "{root / "calc" / "api.py"}", line 7, in total\n'
          f'  File "{root / "calc" / "ops.py"}", line 2, in add\n'
          '  File "/usr/lib/python3/site-packages/lib.py", line 9, in helper\n'
          'TypeError: boom')
    ranking = trace_ranking(calc_bug, _failure(tb), chunk_project(root))
    assert [sc.chunk.qualname for sc in ranking] == ["add", "total"]
    assert ranking[0].rank == 1 and ranking[0].sources == ["trace"]


def test_no_project_frames_gives_empty_ranking(calc_bug):
    tb = "tests/test_api.py:5: AssertionError\nassert 0 == 6"
    assert trace_ranking(calc_bug, _failure(tb), chunk_project(calc_bug.project_dir)) == []
