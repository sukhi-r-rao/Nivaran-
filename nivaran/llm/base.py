"""LLM interface, retry helper, and a scripted fake LLM for tests and offline demos."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable

from ..types import LLMResponse

RETRY_WAITS = (2, 4, 8)


class LLMError(RuntimeError):
    """The LLM could not be reached after all retries."""


class LLM(ABC):
    """complete(messages, json_mode) -> LLMResponse. Messages use role/content dicts."""

    model: str = "unknown"

    @abstractmethod
    def complete(self, messages: list[dict], json_mode: bool = False,
                 temperature: float | None = None, seed: int | None = None) -> LLMResponse:
        """One chat completion. temperature/seed override the deterministic defaults."""


def with_retries(call: Callable[[], LLMResponse], retryable: Callable[[Exception], bool],
                 waits: tuple[int, ...] = RETRY_WAITS, sleep=time.sleep) -> LLMResponse:
    """Retry `call` on retryable errors (connection / HTTP 5xx), waiting 2, 4, 8 seconds."""
    for attempt in range(len(waits) + 1):
        try:
            return call()
        except Exception as e:
            if not retryable(e) or attempt == len(waits):
                raise
            sleep(waits[attempt])
    raise LLMError("unreachable")


class ScriptedLLM(LLM):
    """Returns pre-written replies in order (tests, demos without a model).

    Each reply is a string or a callable(messages) -> str.
    """

    def __init__(self, replies: list, model: str = "scripted") -> None:
        self.replies = list(replies)
        self.model = model
        self.calls: list[list[dict]] = []

    def complete(self, messages, json_mode=False, temperature=None, seed=None):
        self.calls.append([dict(m) for m in messages])
        if not self.replies:
            raise LLMError("ScriptedLLM ran out of replies")
        r = self.replies.pop(0)
        text = r(messages) if callable(r) else r
        prompt_chars = sum(len(m["content"]) for m in messages)
        return LLMResponse(text, prompt_chars // 4, len(text) // 4, 0.0, self.model)
