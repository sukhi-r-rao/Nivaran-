"""Pydantic models that validate the agent's tool calls and the reviewer's verdict."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

TOOLS = ("search_code", "read_function", "run_tests", "run_snippet", "write_patch", "finish")


class ToolCall(BaseModel):
    """One agent answer: {"thought": ..., "tool": ..., "args": {...}}."""

    thought: str = ""
    tool: Literal["search_code", "read_function", "run_tests", "run_snippet", "write_patch",
                  "finish"]
    args: dict = Field(default_factory=dict)


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchCodeArgs(_Args):
    query: str
    k: int = Field(5, ge=1, le=20)


class ReadFunctionArgs(_Args):
    name: str


class RunTestsArgs(_Args):
    pass


class RunSnippetArgs(_Args):
    code: str


class WritePatchArgs(_Args):
    function: str
    code: str


class FinishArgs(_Args):
    explanation: str = ""


ARG_MODELS: dict[str, type[_Args]] = {
    "search_code": SearchCodeArgs, "read_function": ReadFunctionArgs,
    "run_tests": RunTestsArgs, "run_snippet": RunSnippetArgs,
    "write_patch": WritePatchArgs, "finish": FinishArgs,
}


class Verdict(BaseModel):
    """Reviewer output."""

    verdict: Literal["approve", "reject"]
    reason: str = ""


class InvalidCall(ValueError):
    """The model's answer is not a valid tool call; the message is shown to the model."""


def _short(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'value'}: {err['msg']}"
                     for err in e.errors()[:3])


def parse_tool_call(text: str) -> tuple[ToolCall, BaseModel]:
    """Validate a raw reply into (ToolCall, typed args) or raise InvalidCall(reason)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise InvalidCall(f"invalid JSON ({e.msg})") from None
    if not isinstance(data, dict):
        raise InvalidCall("the answer must be a JSON object")
    if data.get("tool") not in TOOLS:
        raise InvalidCall(f"unknown tool {data.get('tool')!r}; use one of {', '.join(TOOLS)}")
    try:
        call = ToolCall.model_validate(data)
        args = ARG_MODELS[call.tool].model_validate(call.args or {})
    except ValidationError as e:
        raise InvalidCall(f"bad arguments: {_short(e)}") from None
    return call, args
