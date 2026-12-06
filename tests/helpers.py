"""Test helpers: a tiny buggy project and LLM reply builders."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

CALC = {
    "conftest.py": "",
    "calc/__init__.py": "",
    "calc/ops.py": """\
        def add(a, b):
            return a - b


        def mul(a, b):
            return a * b
        """,
    "calc/api.py": """\
        from calc.ops import add


        def total(xs):
            s = 0
            for x in xs:
                s = add(s, x)
            return s
        """,
    "tests/test_api.py": """\
        from calc.api import total


        def test_total():
            assert total([1, 2, 3]) == 6
        """,
}

FIXED_ADD = "def add(a, b):\n    return a + b\n"


def write_project(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def reply(code: str, explanation: str = "fixed") -> str:
    """A pipeline-style LLM reply with one python block."""
    return f"Here is the fix.\n```python\n{code}```\nExplanation: {explanation}\n"


def call(tool: str, thought: str = "", **args) -> str:
    """An agent JSON tool call."""
    return json.dumps({"thought": thought or f"use {tool}", "tool": tool, "args": args})
