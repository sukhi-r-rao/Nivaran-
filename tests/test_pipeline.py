"""Pipeline with a scripted fake LLM."""

from helpers import FIXED_ADD, reply
from nivaran.llm.base import ScriptedLLM
from nivaran.pipeline import repair, repair_sampled
from nivaran.retrieval import Hybrid, NoRetrieval

WRONG = "def add(a, b):\n    return a * b\n"


def hybrid():
    return Hybrid(use_vectors=False)


def test_fixes_on_first_attempt(calc_bug):
    llm = ScriptedLLM([reply(FIXED_ADD)])
    r = repair(calc_bug, hybrid(), llm, feedback_rounds=3, config_name="t")
    assert r.status == "pass" and len(r.attempts) == 1
    assert r.target == "calc/ops.py::add"
    assert "+    return a + b" in r.final_diff
    assert r.llm_calls == 1 and r.tokens_in > 0 and r.config_name == "t"
    assert r.retrieval is not None and r.failure.status == "fail"
    # The dataset itself was not modified.
    assert "a - b" in (calc_bug.project_dir / "calc/ops.py").read_text()


def test_fixes_on_third_attempt_with_feedback(calc_bug):
    llm = ScriptedLLM([reply(WRONG), reply("def add(a, b):\n    return b - a\n"),
                       reply(FIXED_ADD)])
    r = repair(calc_bug, hybrid(), llm, feedback_rounds=3)
    assert r.status == "pass" and len(r.attempts) == 3 and r.llm_calls == 3
    assert [a.test.status for a in r.attempts] == ["fail", "fail", "pass"]
    fb = llm.calls[1][-1]["content"]
    assert fb.startswith("Your fix was applied, but the tests still do not pass.")
    assert "```diff" in fb


def test_never_fixes(calc_bug):
    llm = ScriptedLLM([reply(WRONG)] * 2)
    r = repair(calc_bug, NoRetrieval(), llm, feedback_rounds=1)
    assert r.status == "fail" and len(r.attempts) == 2 and r.final_diff
    assert "No code is provided." in r.attempts[0].prompt


def test_unparsable_reply_then_fix(calc_bug):
    llm = ScriptedLLM(["I think add is wrong.", reply(FIXED_ADD)])
    r = repair(calc_bug, hybrid(), llm, feedback_rounds=1)
    assert r.status == "pass"
    assert r.attempts[0].parse_error == "no code block" and r.attempts[0].test is None
    assert llm.calls[1][-1]["content"].startswith("Your reply could not be used: no code block")


def test_all_unparsable_is_error(calc_bug):
    r = repair(calc_bug, hybrid(), ScriptedLLM(["nope"]), feedback_rounds=0)
    assert r.status == "error" and r.error == "no valid patch"


def test_bug_not_reproduced(calc_bug):
    (calc_bug.project_dir / "calc/ops.py").write_text(FIXED_ADD + "\n\ndef mul(a, b):\n"
                                                       "    return a * b\n")
    r = repair(calc_bug, hybrid(), ScriptedLLM([]), feedback_rounds=0)
    assert r.status == "error" and r.error == "bug not reproduced" and r.llm_calls == 0


def test_sampled_control_stops_at_first_pass(calc_bug):
    llm = ScriptedLLM([reply(WRONG), reply(FIXED_ADD), reply(WRONG)])
    r = repair_sampled(calc_bug, hybrid(), llm, k=3)
    assert r.status == "pass" and len(r.attempts) == 2
    # Independent attempts: every call sees only the first prompt.
    assert all(len(c) == 2 for c in llm.calls)
    d = r.to_dict()
    assert d["attempts"][1]["test"]["status"] == "pass"
