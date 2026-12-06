"""Local model through Ollama's /api/chat (temperature 0, seed SEED, num_ctx 16384)."""

from __future__ import annotations

import time

import requests

from .. import config
from ..types import LLMResponse
from .base import LLM, with_retries


def _retryable(e: Exception) -> bool:
    if isinstance(e, (requests.ConnectionError, requests.Timeout)):
        return True
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return e.response.status_code >= 500
    return False


class OllamaClient(LLM):
    """Chat completions from a local Ollama server."""

    def __init__(self, model: str | None = None, host: str | None = None,
                 num_ctx: int = 16384) -> None:
        self.model = model or config.LOCAL_MODEL
        self.host = (host or config.OLLAMA_HOST).rstrip("/")
        self.num_ctx = num_ctx

    def available(self) -> tuple[bool, str]:
        """(ok, message): is the server up and the pinned model pulled?"""
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=5)
            r.raise_for_status()
        except requests.RequestException:
            return False, f"Ollama is not running at {self.host}. Start it with: ollama serve"
        names = {m.get("name") for m in r.json().get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            return False, f"Model {self.model} is not pulled. Run: ollama pull {self.model}"
        return True, "ok"

    def complete(self, messages, json_mode=False, temperature=None, seed=None):
        options = {"temperature": 0 if temperature is None else temperature,
                   "seed": config.SEED if seed is None else seed, "num_ctx": self.num_ctx}
        body = {"model": self.model, "messages": messages, "stream": False, "options": options}
        if json_mode:
            body["format"] = "json"

        def call() -> LLMResponse:
            start = time.monotonic()
            r = requests.post(f"{self.host}/api/chat", json=body, timeout=config.LLM_TIMEOUT_S)
            r.raise_for_status()
            data = r.json()
            return LLMResponse(
                text=data.get("message", {}).get("content", ""),
                prompt_tokens=int(data.get("prompt_eval_count") or 0),
                completion_tokens=int(data.get("eval_count") or 0),
                seconds=round(time.monotonic() - start, 2), model=self.model)

        return with_retries(call, _retryable)
