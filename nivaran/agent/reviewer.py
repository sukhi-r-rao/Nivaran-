"""Reviewer agent: one JSON-mode LLM call that approves or rejects the final patch."""

from __future__ import annotations

import json

from pydantic import ValidationError

from ..datasets.base import Bug
from ..llm.base import LLM
from ..types import LLMResponse
from . import prompts
from .schemas import Verdict


def review(bug: Bug, diff: str, test_output: str, llm: LLM) -> tuple[dict, LLMResponse]:
    """({"verdict": "approve"|"reject", "reason": ...}, response).

    An unparsable reply counts as approve, with the problem noted in the reason.
    """
    msgs = [{"role": "system", "content": prompts.REVIEWER_SYSTEM},
            {"role": "user", "content": prompts.REVIEWER_USER.format(
                description=bug.description, diff=diff, test_output=test_output[-3000:])}]
    resp = llm.complete(msgs, json_mode=True)
    try:
        v = Verdict.model_validate(json.loads(resp.text))
        return {"verdict": v.verdict, "reason": v.reason}, resp
    except (json.JSONDecodeError, ValidationError):
        return {"verdict": "approve", "reason": "reviewer reply could not be parsed",
                "unparsed": True}, resp
