"""The fixed repair loop (spec 11.9): reproduce, index, retrieve, generate, validate, retry."""

from __future__ import annotations

import time
from collections.abc import Callable

from . import config
from .datasets.base import Bug
from .indexing.cache import get_or_build_index
from .llm import prompts
from .llm.base import LLM
from .patching.apply import apply_patch
from .patching.extract import ParseError, extract_and_choose_target
from .retrieval.base import Retriever
from .runner import FAIL, PASS, TIMEOUT, TestResult, run_tests
from .types import Attempt, RepairResult

EventFn = Callable[[str, dict], None]


def _noop(event: str, data: dict) -> None:
    pass


def reproduce(bug: Bug, result: RepairResult, extra_tests: dict | None = None
              ) -> TestResult | None:
    """Run the tests on the buggy code; set an error on `result` if the bug does not fail."""
    failure = run_tests(bug, extra_tests=extra_tests)
    result.failure = failure
    if failure.status not in (FAIL, TIMEOUT):
        result.status = "error"
        result.error = "bug not reproduced"
        return None
    return failure


def _try_attempt(bug: Bug, reply: str, ret, index, extra_tests) -> tuple:
    """(code target chunk, diff, test result, parse_error) for one LLM reply."""
    try:
        code, target = extract_and_choose_target(reply, ret, index.chunks)
        new_text, diff = apply_patch(bug.project_dir, target, code)
    except ParseError as e:
        return None, "", None, str(e)
    test = run_tests(bug, new_text, extra_tests=extra_tests, target_file=target.file)
    return target, diff, test, None


def _finish(result: RepairResult, start: float) -> RepairResult:
    result.seconds = time.monotonic() - start
    return result


def _final_status(result: RepairResult) -> None:
    """Status of a run where no attempt passed: last test status, else error."""
    tested = [a for a in result.attempts if a.test is not None]
    if tested:
        last = tested[-1]
        result.status = last.test.status if last.test.status != PASS else "fail"
        result.final_diff, result.target = last.diff, last.target
    else:
        result.status = "error"
        result.error = result.error or "no valid patch"


def repair(bug: Bug, retriever: Retriever, llm: LLM, feedback_rounds: int, samples: int = 1,
           config_name: str = "", on_event: EventFn | None = None,
           extra_tests: dict[str, str] | None = None) -> RepairResult:
    """Repair one bug with 1 + feedback_rounds attempts; stops at the first passing patch."""
    if samples > 1:
        return repair_sampled(bug, retriever, llm, samples, config_name, on_event)
    emit = on_event or _noop
    start = time.monotonic()
    result = RepairResult(bug.bug_id, config_name)
    failure = reproduce(bug, result, extra_tests)
    emit("reproduced", {"failure": result.failure})
    if failure is None:
        return _finish(result, start)
    index = get_or_build_index(bug.project_dir)
    ret = retriever.retrieve(bug, failure, index)
    result.retrieval = ret
    emit("retrieved", {"retrieval": ret})
    messages = [{"role": "system", "content": prompts.SYSTEM},
                {"role": "user", "content": prompts.first_user_msg(bug, failure, ret)}]
    for i in range(1 + feedback_rounds):
        emit("generating", {"attempt": i})
        resp = llm.complete(messages)
        result.count(resp)
        target, diff, test, err = _try_attempt(bug, resp.text, ret, index, extra_tests)
        att = Attempt(i, messages[-1]["content"], resp, target.chunk_id if target else None,
                      diff, err, test)
        result.attempts.append(att)
        emit("attempt", {"attempt": att})
        if test is not None and test.status == PASS:
            result.status, result.final_diff = PASS, diff
            result.target = att.target
            return _finish(result, start)
        messages += [{"role": "assistant", "content": resp.text},
                     {"role": "user", "content": prompts.feedback_msg(diff, test, err)}]
    _final_status(result)
    return _finish(result, start)


def repair_sampled(bug: Bug, retriever: Retriever, llm: LLM, k: int, config_name: str = "",
                   on_event: EventFn | None = None) -> RepairResult:
    """Equal-budget control (pass@k): k independent first attempts, no feedback,
    seeds SEED..SEED+k-1, temperature 0.8; stops at the first passing attempt."""
    emit = on_event or _noop
    start = time.monotonic()
    result = RepairResult(bug.bug_id, config_name)
    failure = reproduce(bug, result)
    emit("reproduced", {"failure": result.failure})
    if failure is None:
        return _finish(result, start)
    index = get_or_build_index(bug.project_dir)
    ret = retriever.retrieve(bug, failure, index)
    result.retrieval = ret
    emit("retrieved", {"retrieval": ret})
    messages = [{"role": "system", "content": prompts.SYSTEM},
                {"role": "user", "content": prompts.first_user_msg(bug, failure, ret)}]
    for i in range(k):
        emit("generating", {"attempt": i})
        resp = llm.complete(messages, temperature=0.8, seed=config.SEED + i)
        result.count(resp)
        target, diff, test, err = _try_attempt(bug, resp.text, ret, index, None)
        att = Attempt(i, messages[-1]["content"], resp, target.chunk_id if target else None,
                      diff, err, test)
        result.attempts.append(att)
        emit("attempt", {"attempt": att})
        if test is not None and test.status == PASS:
            result.status, result.final_diff, result.target = PASS, diff, att.target
            return _finish(result, start)
    _final_status(result)
    return _finish(result, start)
