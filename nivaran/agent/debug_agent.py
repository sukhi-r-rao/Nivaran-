"""Debug Agent: a plain-Python ReAct loop over the six tools, with step limit, reviewer
and fallback to the fixed pipeline (spec 11.10). No agent framework is used."""

from __future__ import annotations

import json
import time

from .. import config
from ..datasets.base import Bug
from ..indexing.cache import get_or_build_index
from ..llm import prompts as pprompts
from ..llm.base import LLM
from ..pipeline import EventFn, _noop, repair, reproduce
from ..retrieval.hybrid import Hybrid
from ..runner import PASS
from ..types import AgentStep, RepairResult
from . import prompts
from .reviewer import review
from .schemas import InvalidCall, parse_tool_call
from .test_writer import repro_path, write_repro_test
from .tools import AgentTools, ToolError

OBS_LIMIT, OBS_TAIL = 4000, 500
SEP = "... [truncated] ..."


def truncate(text: str, limit: int = OBS_LIMIT, tail: int = OBS_TAIL) -> str:
    """Keep the start and the last `tail` characters, joined by '... [truncated] ...'."""
    if len(text) <= limit:
        return text
    head = limit - tail - len(SEP)
    return text[:head] + SEP + text[-tail:]


# An identical tool call (same arguments, same patch) this many times ends the agent.
REPEAT_LIMIT = 3


class DebugAgent:
    """Runs one agent repair; build with agent_plus=True for test-writer + reviewer."""

    def __init__(self, llm: LLM, max_steps: int | None = None, agent_plus: bool = False,
                 use_vectors: bool = True, on_event: EventFn | None = None) -> None:
        self.llm = llm
        self.max_steps = max_steps or config.AGENT_MAX_STEPS
        self.agent_plus = agent_plus
        self.use_vectors = use_vectors
        self.emit = on_event or _noop

    def run(self, bug: Bug, config_name: str = "") -> RepairResult:
        """Repair a bug in agent mode; falls back to the pipeline (B3, 1 round) on failure."""
        start = time.monotonic()
        result = RepairResult(bug.bug_id, config_name)
        failure = reproduce(bug, result)
        self.emit("reproduced", {"failure": result.failure})
        if failure is None:
            result.seconds = time.monotonic() - start
            return result
        index = get_or_build_index(bug.project_dir)
        extra: dict[str, str] = {}
        if self.agent_plus:
            self.emit("test_writer", {"status": "running"})
            text, resp, tres = write_repro_test(bug, failure, index, self.llm,
                                                 self.use_vectors)
            result.count(resp)
            result.repro_test = text
            if text:
                extra[repro_path(bug)] = text
            self.emit("test_writer", {"status": "done", "test": text, "result": tres,
                                      "raw": resp.text})
        tools = AgentTools(bug, index, failure, extra, self.use_vectors)
        ok = self._loop(bug, failure, tools, result)
        if ok:
            result.status, result.final_diff = PASS, tools.diff
            result.target = tools.target.chunk_id if tools.target else None
        else:
            self._fallback(bug, result)
        result.seconds = time.monotonic() - start
        return result

    def _first_messages(self, bug: Bug, failure, tools: AgentTools) -> list[dict]:
        note = ""
        if tools.extra_tests.get(repro_path(bug)):
            note = prompts.REPRO_NOTE.format(test=tools.extra_tests[repro_path(bug)])
        return [{"role": "system",
                 "content": prompts.DEBUG_SYSTEM.format(max_steps=self.max_steps)},
                {"role": "user", "content": prompts.DEBUG_FIRST_USER.format(
                    description=bug.description, error_text=pprompts.error_text(failure),
                    repro_note=note)}]

    def _loop(self, bug: Bug, failure, tools: AgentTools, result: RepairResult) -> bool:
        """The ReAct loop. True when a patch passed the tests and was accepted."""
        messages = self._first_messages(bug, failure, tools)
        invalid_streak, rejects = 0, 0
        seen: dict[str, list[int]] = {}  # identical (tool, args, patch) -> step indexes
        for i in range(self.max_steps):
            resp = self.llm.complete(messages, json_mode=True)
            result.count(resp)
            step = AgentStep(i, "", "", {}, "", False, resp.prompt_tokens,
                             resp.completion_tokens, resp.seconds, resp.text)
            done = False
            try:
                call, args = parse_tool_call(resp.text)
                step.thought, step.tool, step.args = call.thought, call.tool, args.model_dump()
                step.valid = True
                invalid_streak = 0
                if call.tool == "finish":
                    obs, done, rejects = self._finish(bug, tools, result, args.explanation,
                                                      rejects)
                else:
                    key = json.dumps([call.tool, step.args, tools.diff], sort_keys=True,
                                     default=str)
                    seen.setdefault(key, []).append(i)
                    obs = tools.dispatch(call.tool, step.args)
                    if len(seen[key]) >= REPEAT_LIMIT:
                        step.observation = truncate(obs)
                        result.agent_steps.append(step)
                        self.emit("step", {"step": step})
                        result.error = (f"repeated the same {call.tool} call "
                                        f"{REPEAT_LIMIT} times without progress")
                        return False
                    if len(seen[key]) > 1:
                        obs = prompts.REPEAT_WARNING.format(
                            tool=call.tool, step=seen[key][0] + 1) + "\n\n" + obs
            except InvalidCall as e:
                invalid_streak += 1
                obs = f"Error: {e}. Answer with one valid JSON tool call."
            except ToolError as e:
                obs = f"Error: {e}"
            step.observation = truncate(obs)
            result.agent_steps.append(step)
            self.emit("step", {"step": step})
            if done:
                return True
            if invalid_streak >= 2:
                result.error = "two invalid tool calls in a row"
                return False
            messages += [{"role": "assistant", "content": resp.text},
                         {"role": "user", "content": f"Observation:\n{step.observation}"}]
        result.error = result.error or "step limit reached"
        return False

    def _finish(self, bug: Bug, tools: AgentTools, result: RepairResult, explanation: str,
                rejects: int) -> tuple[str, bool, int]:
        """(observation, accepted, rejects) for a finish() call."""
        why_not = tools.can_finish()
        if why_not:
            return f"Error: finish() refused. {why_not}", False, rejects
        if not self.agent_plus:
            return "Finished.", True, rejects
        test_out = tools.last_test.output_tail if tools.last_test else ""
        verdict, resp = review(bug, tools.diff, test_out, self.llm)
        result.count(resp)
        verdict = {**verdict, "explanation": explanation, "rejects": rejects}
        if verdict["verdict"] == "reject" and rejects == 0:
            result.reviewer = {**verdict, "rejects": 1}
            self.emit("reviewer", {"verdict": result.reviewer})
            return (f"Reviewer rejected the patch: {verdict['reason']} "
                    "Fix the cause, not the symptom, then run_tests() and finish()."), False, 1
        if verdict["verdict"] == "reject":
            verdict["disagreed"] = True
        result.reviewer = verdict
        self.emit("reviewer", {"verdict": verdict})
        return f"Reviewer verdict: {verdict['verdict']}. Finished.", True, rejects

    def _fallback(self, bug: Bug, result: RepairResult) -> None:
        """Run the fixed pipeline (hybrid retrieval, 1 feedback round); mark fallback."""
        self.emit("fallback", {"reason": result.error})
        fb = repair(bug, Hybrid(use_vectors=self.use_vectors), self.llm, 1,
                    config_name=result.config_name, on_event=self.emit)
        result.fallback = True
        result.agent_error = result.error
        result.status, result.final_diff, result.target = fb.status, fb.final_diff, fb.target
        result.attempts, result.retrieval = fb.attempts, fb.retrieval
        result.llm_calls += fb.llm_calls
        result.tokens_in += fb.tokens_in
        result.tokens_out += fb.tokens_out
        result.error = fb.error if fb.status != PASS else None


def run_agent(bug: Bug, llm: LLM, agent_plus: bool = False, config_name: str = "",
              on_event: EventFn | None = None, max_steps: int | None = None,
              use_vectors: bool = True) -> RepairResult:
    """Convenience wrapper: DebugAgent(...).run(bug)."""
    return DebugAgent(llm, max_steps, agent_plus, use_vectors, on_event).run(bug, config_name)
