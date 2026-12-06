"""A run interrupted after 2 of 4 bugs continues at bug 3."""

from dataclasses import replace

import pytest

from experiments.run import run_config
from helpers import FIXED_ADD, reply
from nivaran.llm.base import LLMError, ScriptedLLM
from nivaran.logging import log_path, read_log

CFG = {"name": "test_resume", "dataset": "planted", "retriever": "none", "mode": "pipeline",
       "feedback_rounds": 0, "samples": 1, "model": "local", "top_k": 5, "bugs": "all"}


def four_bugs(calc_bug):
    return [replace(calc_bug, bug_id=f"planted/calc-0{i}") for i in range(1, 5)]


def test_resume_after_interrupt(calc_bug):
    bugs = four_bugs(calc_bug)

    class Crash(ScriptedLLM):
        def complete(self, *a, **k):
            if len(self.calls) == 2:
                raise KeyboardInterrupt  # simulate killing the process after 2 bugs
            return super().complete(*a, **k)

    with pytest.raises(KeyboardInterrupt):
        run_config(CFG, llm=Crash([reply(FIXED_ADD)] * 4), bugs=bugs, out=lambda *_: None)
    assert [r["bug_id"] for r in read_log(log_path("test_resume"))] == \
        ["planted/calc-01", "planted/calc-02"]

    llm = ScriptedLLM([reply(FIXED_ADD)] * 2)
    run_config(CFG, llm=llm, bugs=bugs, out=lambda *_: None)
    recs = read_log(log_path("test_resume"))
    assert [r["bug_id"] for r in recs] == [f"planted/calc-0{i}" for i in range(1, 5)]
    assert len(llm.calls) == 2  # only bugs 3 and 4 were run again
    assert all(r["status"] == "pass" and r["config"]["name"] == "test_resume" for r in recs)
    assert {"model", "nivaran_version", "git_commit", "timestamp"} <= set(recs[0])


def test_crashing_bug_is_logged_and_run_continues(calc_bug):
    bugs = four_bugs(calc_bug)[:2]

    class Boom(ScriptedLLM):
        def complete(self, *a, **k):
            if not self.calls:
                self.calls.append([])
                raise LLMError("server exploded")
            return super().complete(*a, **k)

    run_config(CFG, llm=Boom([reply(FIXED_ADD)]), bugs=bugs, out=lambda *_: None)
    recs = read_log(log_path("test_resume"))
    assert recs[0]["status"] == "error" and "server exploded" in recs[0]["error"]
    assert recs[1]["status"] == "pass"
