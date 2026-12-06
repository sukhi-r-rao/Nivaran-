"""LLM clients with fake transports: request bodies, parsing, retries, missing key."""

from types import SimpleNamespace

import pytest
import requests

from nivaran import config
from nivaran.llm import api_client, base, ollama_client
from nivaran.llm.api_client import APIClient, MissingAPIKey, _json_only, get_llm
from nivaran.llm.ollama_client import OllamaClient


class FakeResp:
    def __init__(self, data, status=200):
        self._data, self.status_code = data, status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(base.with_retries, "__defaults__", ((0, 0, 0), lambda s: None))


def needs_sdk():
    """The anthropic SDK (its native jiter module can be blocked by Windows app control)."""
    return pytest.importorskip("anthropic", reason="anthropic SDK cannot be imported here")


# ---------------------------------------------------------------- Ollama
def test_ollama_available(monkeypatch):
    c = OllamaClient(model="m:7b", host="http://h:1/")
    assert c.host == "http://h:1"
    monkeypatch.setattr(requests, "get",
                        lambda url, timeout: FakeResp({"models": [{"name": "m:7b"}]}))
    assert c.available() == (True, "ok")
    monkeypatch.setattr(requests, "get",
                        lambda url, timeout: FakeResp({"models": [{"name": "other"}]}))
    ok, msg = c.available()
    assert not ok and "ollama pull m:7b" in msg


def test_ollama_down(monkeypatch):
    def boom(url, timeout):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(requests, "get", boom)
    ok, msg = OllamaClient(host="http://h:1").available()
    assert not ok and "ollama serve" in msg


def test_ollama_complete_body_and_parse(monkeypatch):
    seen = {}

    def post(url, json, timeout):
        seen.update(url=url, body=json)
        return FakeResp({"message": {"content": "{\"a\": 1}"}, "prompt_eval_count": 12,
                         "eval_count": 3})
    monkeypatch.setattr(requests, "post", post)
    r = OllamaClient(model="m", host="http://h").complete(
        [{"role": "user", "content": "hi"}], json_mode=True)
    assert seen["url"] == "http://h/api/chat"
    assert seen["body"]["format"] == "json" and seen["body"]["stream"] is False
    assert seen["body"]["options"] == {"temperature": 0, "seed": config.SEED,
                                       "num_ctx": 16384}
    assert (r.text, r.prompt_tokens, r.completion_tokens, r.model) == ('{"a": 1}', 12, 3, "m")


def test_ollama_retries_server_errors_not_client_errors(monkeypatch):
    calls = {"n": 0}

    def flaky(url, json, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp({}, status=503)
        return FakeResp({"message": {"content": "ok"}})
    monkeypatch.setattr(requests, "post", flaky)
    assert OllamaClient(host="http://h").complete([]).text == "ok" and calls["n"] == 2

    monkeypatch.setattr(requests, "post", lambda url, json, timeout: FakeResp({}, 400))
    with pytest.raises(requests.HTTPError):
        OllamaClient(host="http://h").complete([])
    assert ollama_client._retryable(requests.Timeout())


# ---------------------------------------------------------------- API
def test_json_only():
    assert _json_only('Here:\n```json\n{"a": [1, 2]}\n```') == '{"a": [1, 2]}'
    assert _json_only("no json") == "no json"
    assert _json_only("{broken") == "{broken"


def test_api_needs_key(monkeypatch):
    monkeypatch.delenv("NIVARAN_API_KEY", raising=False)
    with pytest.raises(MissingAPIKey):
        APIClient()
    with pytest.raises(ValueError):
        get_llm("other")
    assert isinstance(get_llm("local"), OllamaClient)


class FakeMessages:
    def __init__(self, sink):
        self.sink = sink

    def create(self, **kw):
        self.sink.append(kw)
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking="..."),
                     SimpleNamespace(type="text", text='Sure: {"ok": true}')],
            usage=SimpleNamespace(input_tokens=50, output_tokens=7))


def test_api_complete_splits_system_and_strips_json(monkeypatch):
    needs_sdk()
    sink: list[dict] = []
    monkeypatch.setenv("NIVARAN_API_KEY", "test-key")
    client = APIClient(model="claude-test", effort="low")
    client._client = SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages(sink)),
                                     messages=FakeMessages(sink))
    r = client.complete([{"role": "system", "content": "be brief"},
                         {"role": "user", "content": "fix it"}], json_mode=True)
    assert r.text == '{"ok": true}' and (r.prompt_tokens, r.completion_tokens) == (50, 7)
    kw = sink[0]
    assert kw["model"] == "claude-test" and kw["messages"] == [
        {"role": "user", "content": "fix it"}]
    assert kw["system"].startswith("be brief") and api_client.JSON_INSTRUCTION in kw["system"]
    assert kw["output_config"] == {"effort": "low"}
    assert "temperature" not in kw  # current Claude models reject sampling parameters
