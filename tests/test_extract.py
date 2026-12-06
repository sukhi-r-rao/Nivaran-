"""Extracting the function from LLM replies and choosing the target chunk."""

import pytest

from nivaran.patching.extract import ParseError, choose_target, extract_function
from nivaran.types import Chunk, RetrievalResult, ScoredChunk


def test_fenced_python_block():
    code, name = extract_function("x\n```python\ndef f(a):\n    return a\n```\nExplanation: y")
    assert name == "f" and code.startswith("def f(a):")


def test_plain_fence_and_imports():
    code, name = extract_function("```\nimport math\n\ndef g(x):\n    return math.sqrt(x)\n```")
    assert name == "g" and "import math" in code


def test_unfenced_reply_is_parse_error():
    with pytest.raises(ParseError, match="no code block"):
        extract_function("def f():\n    return 1")


def test_syntax_error():
    with pytest.raises(ParseError, match="syntax error"):
        extract_function("```python\ndef f(:\n    pass\n```")


def test_several_defs_pick_retrieved_name():
    reply = "```python\ndef helper():\n    return 1\n\ndef add(a, b):\n    return a + b\n```"
    code, name = extract_function(reply, {"add"})
    assert name == "add" and "helper" not in code
    with pytest.raises(ParseError, match="several functions"):
        extract_function(reply, {"other"})


def _c(file, qual, kind="function"):
    return Chunk(f"{file}::{qual}", file, qual, kind, 1, 2, "")


def test_choose_target_order_and_ambiguity():
    a1, a2, m = _c("x.py", "run"), _c("y.py", "run"), _c("z.py", "Job.run", "method")
    ret = RetrievalResult("hybrid", "q", [ScoredChunk(a2, 1, 1), ScoredChunk(m, 1, 2)], 0)
    assert choose_target("run", ret, [a1, a2, m]) is a2          # best retrieval rank
    with pytest.raises(ParseError, match="not found"):
        choose_target("missing", ret, [a1, a2, m])
    with pytest.raises(ParseError, match="ambiguous"):
        choose_target("run", None, [a1, a2])                   # nothing retrieved
    assert choose_target("Job.run", None, [m]) is m
