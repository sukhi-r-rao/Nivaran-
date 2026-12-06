"""Debug Agent with a scripted fake LLM."""

import json

import pytest

from helpers import FIXED_ADD, call, reply
from nivaran.agent.debug_agent import run_agent, truncate
from nivaran.agent.schemas import InvalidCall, parse_tool_call
from nivaran.llm.base import ScriptedLLM

PATCH = call("write_patch", function="add", code=FIXED_ADD)
HARDCODE = call("write_patch", function="add",
                code="def add(a, b):\n    if (a, b) == (0, 1):\n        return 1\n"
                     "    return a + b\n")


def run(bug, replies, plus=False, steps=10):
    llm = ScriptedLLM(replies)
    return run_agent(bug, llm, agent_plus=plus, max_steps=steps, use_vectors=False), llm


def test_normal_path(calc_bug):
    r, _ = run(calc_bug, [call("search_code", query="add total"),
                          call("read_function", name="add"), PATCH, call("run_tests"),
                          call("finish", explanation="add subtracted")])
    assert r.status == "pass" and not r.fallback
    assert [s.tool for s in r.agent_steps] == ["search_code", "read_function", "write_patch",
                                               "run_tests", "finish"]
    assert "calc/ops.py:1-2 add" in r.agent_steps[0].observation
    assert "    1 | def add(a, b):" in r.agent_steps[1].observation
    assert r.agent_steps[3].observation.startswith("status: pass")
    assert "+    return a + b" in r.final_diff and r.llm_calls == 5


def test_invalid_json_twice_falls_back(calc_bug):
    r, _ = run(calc_bug, ["not json", '{"tool": "dance"}', reply(FIXED_ADD)])
    assert r.fallback and r.status == "pass"
    assert r.agent_error == "two invalid tool calls in a row"
    assert [s.valid for s in r.agent_steps] == [False, False]
    assert r.agent_steps[0].observation.startswith("Error: invalid JSON")


def test_finish_before_passing_tests_is_rejected(calc_bug):
    r, _ = run(calc_bug, [call("finish", explanation="done"), PATCH,
                          call("finish", explanation="done"), call("run_tests"),
                          call("finish", explanation="done")])
    assert r.status == "pass" and not r.fallback
    assert "finish() refused" in r.agent_steps[0].observation
    assert "finish() refused" in r.agent_steps[2].observation


def test_second_function_patch_rejected(calc_bug):
    other = call("write_patch", function="mul", code="def mul(a, b):\n    return b * a\n")
    r, _ = run(calc_bug, [PATCH, other, call("run_tests"), call("finish")])
    assert "Only one function may be patched" in r.agent_steps[1].observation
    assert r.status == "pass" and "b * a" not in r.final_diff


def test_reviewer_reject_then_approve(calc_bug):
    repro = ("```python\nfrom calc.api import total\n\ndef test_nivaran_repro():\n"
             "    assert total([2, 2]) == 4\n```")
    reject = json.dumps({"verdict": "reject", "reason": "special-cases the test input"})
    approve = json.dumps({"verdict": "approve", "reason": "fixes the operator"})
    r, _ = run(calc_bug, [repro, HARDCODE, call("run_tests"), call("finish"), reject,
                          PATCH, call("run_tests"), call("finish"), approve], plus=True)
    assert r.repro_test and "test_nivaran_repro" in r.repro_test
    assert "Reviewer rejected" in r.agent_steps[2].observation
    assert r.status == "pass" and r.reviewer["verdict"] == "approve"
    assert r.reviewer["rejects"] == 1 and "(0, 1)" not in r.final_diff


def test_repro_test_not_kept_when_not_assertion(calc_bug):
    bad = "```python\nimport does_not_exist\n\ndef test_nivaran_repro():\n    assert 1\n```"
    r, _ = run(calc_bug, [bad, PATCH, call("run_tests"), call("finish"),
                          json.dumps({"verdict": "approve", "reason": "ok"})], plus=True)
    assert r.repro_test is None and r.status == "pass"


def test_step_limit_then_fallback(calc_bug):
    r, _ = run(calc_bug, [call("run_tests"), call("read_function", name="add"),
                          call("search_code", query="total"), reply(FIXED_ADD)], steps=3)
    assert len(r.agent_steps) == 3 and r.fallback and r.agent_error == "step limit reached"
    assert r.status == "pass" and r.attempts


def test_schema_and_truncate():
    with pytest.raises(InvalidCall, match="bad arguments"):
        parse_tool_call(json.dumps({"thought": "", "tool": "read_function", "args": {}}))
    _, a = parse_tool_call(call("search_code", query="x"))
    assert a.k == 5
    t = truncate("a" * 5000 + "TAIL")
    assert len(t) == 4000 and t.endswith("TAIL") and "... [truncated] ..." in t


def test_repeated_call_warns_then_ends(calc_bug):
    read = call("read_function", name="add")
    r, _ = run(calc_bug, [read, read, read, reply(FIXED_ADD)])
    assert r.agent_steps[1].observation.startswith("Warning: you already called read_function")
    assert "at step 1" in r.agent_steps[1].observation
    assert len(r.agent_steps) == 3
    assert r.agent_error == "repeated the same read_function call 3 times without progress"
    assert r.fallback and r.status == "pass"


def test_same_call_after_new_patch_is_not_a_repeat(calc_bug):
    bad = call("write_patch", function="add", code="def add(a, b):\n    return a * b\n")
    r, _ = run(calc_bug, [bad, call("run_tests"), PATCH, call("run_tests"),
                          call("finish", explanation="operator")])
    assert r.status == "pass" and not r.fallback
    assert not any(s.observation.startswith("Warning") for s in r.agent_steps)


def test_search_failure_is_reported_not_silently_degraded(calc_bug, monkeypatch):
    from nivaran.agent.tools import AgentTools, ToolError
    from nivaran.retrieval.hybrid import Hybrid

    def broken(self, *a, **k):
        raise OSError("embedding server unreachable")
    monkeypatch.setattr(Hybrid, "rank", broken)
    tools = AgentTools(calc_bug, None, None)
    with pytest.raises(ToolError, match="search_code failed: OSError"):
        tools.search_code("add")
