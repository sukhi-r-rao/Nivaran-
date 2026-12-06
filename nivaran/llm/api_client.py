"""Reference API model: Anthropic Claude through the official `anthropic` SDK.

The key is read only from NIVARAN_API_KEY and never logged. The model name comes from
config (NIVARAN_API_MODEL, default claude-opus-5-5). Current Claude models reject
sampling parameters (temperature/seed), so determinism is not guaranteed for this model;
see docs/DECISIONS.md.
"""

from __future__ import annotations

import json
import re
import time

from .. import config
from ..types import LLMResponse
from .base import LLM, with_retries

JSON_INSTRUCTION = ("\n\nAnswer with exactly one JSON object and nothing else "
                    "(no prose, no code fences).")


class MissingAPIKey(RuntimeError):
    """Raised when NIVARAN_API_KEY is not set."""


def _retryable(e: Exception) -> bool:
    import anthropic
    if isinstance(e, (anthropic.APIConnectionError, anthropic.RateLimitError)):
        return True
    return isinstance(e, anthropic.APIStatusError) and e.status_code >= 500


def _json_only(text: str) -> str:
    """Strip code fences / prose around a JSON object."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return text
    candidate = m.group(0)
    try:
        json.loads(candidate)
        return candidate
    except json.JSONDecodeError:
        return text


class APIClient(LLM):
    """Claude via the Messages API."""

    def __init__(self, model: str | None = None, effort: str | None = None) -> None:
        key = config.api_key()
        if not key:
            raise MissingAPIKey("NIVARAN_API_KEY is not set; the API model is unavailable. "
                                "Set it in your environment to run API configurations.")
        import anthropic
        self._client = anthropic.Anthropic(api_key=key, max_retries=0,
                                           timeout=config.LLM_TIMEOUT_S)
        self.model = model or config.API_MODEL
        self.effort = effort or config.API_EFFORT

    def _create(self, system: str, msgs: list[dict]):
        kwargs = dict(model=self.model, max_tokens=16000, system=system, messages=msgs,
                      output_config={"effort": self.effort})
        try:
            # Server-side refusal fallback (beta): a policy decline is retried on a
            # fallback model inside the same call.
            return self._client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        except TypeError:  # older SDK without the fallbacks parameter
            return self._client.messages.create(**kwargs)

    def complete(self, messages, json_mode=False, temperature=None, seed=None):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        msgs = [{"role": m["role"], "content": m["content"]}
                for m in messages if m["role"] != "system"]
        if json_mode:
            system += JSON_INSTRUCTION

        def call() -> LLMResponse:
            start = time.monotonic()
            resp = self._create(system, msgs)
            text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
            if json_mode:
                text = _json_only(text)
            return LLMResponse(text, int(resp.usage.input_tokens),
                               int(resp.usage.output_tokens),
                               round(time.monotonic() - start, 2), self.model)

        return with_retries(call, _retryable)


def get_llm(name: str) -> LLM:
    """'local' -> OllamaClient, 'api' -> APIClient."""
    if name == "local":
        from .ollama_client import OllamaClient
        return OllamaClient()
    if name == "api":
        return APIClient()
    raise ValueError(f"unknown model {name!r}; use 'local' or 'api'")
