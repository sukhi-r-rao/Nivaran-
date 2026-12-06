"""Test-writer agent: one LLM call that writes an extra reproduction test (spec 11.10)."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from ..datasets.base import Bug
from ..llm import prompts as pprompts
from ..llm.base import LLM
from ..patching.extract import ParseError, code_block
from ..retrieval.hybrid import Hybrid
from ..runner import FAIL, TestResult, run_tests
from ..types import LLMResponse, RetrievalResult
from . import prompts

REPRO_FILE = "nivaran_repro_test.py"


def repro_path(bug: Bug) -> str:
    """Where the repro test goes: next to the failing test, so its imports work there too."""
    test_file, _ = failing_test_source(bug)
    parent = Path(test_file).parent.as_posix() if test_file != "(unknown)" else "."
    return REPRO_FILE if parent in ("", ".") else f"{parent}/{REPRO_FILE}"
_BAD = re.compile(r"\b(ImportError|ModuleNotFoundError|SyntaxError|NameError|"
                  r"AttributeError|TypeError|IndentationError|fixture .* not found)\b")


def failing_test_source(bug: Bug) -> tuple[str, str]:
    """(path, source) of the first failing test file in test_cmd."""
    for arg in bug.test_cmd:
        path = arg.split("::")[0]
        p = Path(bug.project_dir) / path
        if path.endswith(".py") and p.is_file():
            return path, p.read_text(encoding="utf-8", errors="replace")[:6000]
    return "(unknown)", ""


def is_kept(result: TestResult) -> bool:
    """Kept only if the test fails with an AssertionError on the buggy code."""
    if result.status != FAIL or result.errors or result.failed < 1:
        return False
    text = result.first_failure or ""
    if _BAD.search(text):
        return False
    return "AssertionError" in text or bool(re.search(r"^\s*(E\s+)?assert ", text, re.M)) \
        or "assert " in text.split("\n", 1)[0]


def write_repro_test(bug: Bug, failure: TestResult, index, llm: LLM,
                     use_vectors: bool = True
                     ) -> tuple[str | None, LLMResponse, TestResult | None]:
    """(kept test text or None, the LLM response, the test result on buggy code)."""
    ret = Hybrid(top_k=3, use_vectors=use_vectors).retrieve(bug, failure, index)
    test_file, test_src = failing_test_source(bug)
    msgs = [{"role": "system", "content": prompts.TEST_WRITER_SYSTEM},
            {"role": "user", "content": prompts.TEST_WRITER_USER.format(
                description=bug.description, error_text=pprompts.error_text(failure),
                test_file=test_file, test_source=test_src,
                code=pprompts.code_section(RetrievalResult(ret.method, ret.query,
                                                           ret.chunks[:3], 0.0)))}]
    resp = llm.complete(msgs)
    try:
        text = code_block(resp.text)
    except ParseError:
        return None, resp, None
    if "def test_nivaran_repro" not in text:
        return None, resp, None
    only_repro = replace(bug, test_cmd=[])
    result = run_tests(only_repro, extra_tests={repro_path(bug): text})
    return (text if is_kept(result) else None), resp, result
