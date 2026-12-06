"""Pull the corrected function out of an LLM reply and choose which chunk it replaces
(spec 11.8)."""

from __future__ import annotations

import ast
import re
import textwrap

from ..types import Chunk, RetrievalResult

_FENCE_PY = re.compile(r"```(?:python|py|python3)[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_FENCE_ANY = re.compile(r"```[^\n`]*\n(.*?)```", re.DOTALL)


class ParseError(ValueError):
    """The reply cannot be turned into a patch; the message goes back to the LLM."""


def code_block(reply: str) -> str:
    """First ```python block, else first ``` block, else ParseError('no code block')."""
    m = _FENCE_PY.search(reply or "") or _FENCE_ANY.search(reply or "")
    if not m:
        raise ParseError("no code block")
    return textwrap.dedent(m.group(1)).strip("\n") + "\n"


def extract_function(reply: str, known_names: set[str] | None = None) -> tuple[str, str]:
    """(code, name): exactly one top-level def, optionally preceded by import lines.

    With several defs, keep the one whose name matches a retrieved chunk.
    """
    code = code_block(reply)
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ParseError(f"syntax error: {e.msg} (line {e.lineno})") from None
    defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    if not defs:
        raise ParseError("no function definition in the code block")
    if len(defs) > 1:
        matches = [d for d in defs if known_names and d.name in known_names]
        if len(matches) != 1:
            raise ParseError("several functions")
        chosen = matches[0]
    else:
        chosen = defs[0]
    lines = code.splitlines()
    start = chosen.decorator_list[0].lineno if chosen.decorator_list else chosen.lineno
    parts = [ast.get_source_segment(code, imp) or "" for imp in imports]
    parts.append("\n".join(lines[start - 1:chosen.end_lineno]))
    return "\n".join(p for p in parts if p) + "\n", chosen.name


def _matches(chunk: Chunk, name: str) -> bool:
    return chunk.kind in ("function", "method") and (
        chunk.qualname == name or chunk.name == name.split(".")[-1])


def choose_target(name: str, ret: RetrievalResult | None, all_chunks: list[Chunk]) -> Chunk:
    """Match the function name: retrieved chunks, then the top chunk's file, then project."""
    retrieved = [sc for sc in (ret.chunks if ret else [])]
    top_file = retrieved[0].chunk.file if retrieved else None

    stage1 = [sc for sc in retrieved if _matches(sc.chunk, name)]
    if len(stage1) == 1:
        return stage1[0].chunk
    if len(stage1) > 1:
        best = min(sc.rank for sc in stage1)
        top = [sc for sc in stage1 if sc.rank == best]
        if len(top) == 1:
            return top[0].chunk
        in_file = [sc for sc in top if sc.chunk.file == top_file]
        if len(in_file) == 1:
            return in_file[0].chunk
        raise ParseError("ambiguous function name")

    if top_file is not None:
        stage2 = [c for c in all_chunks if c.file == top_file and _matches(c, name)]
        if len(stage2) == 1:
            return stage2[0]
        if len(stage2) > 1:
            raise ParseError("ambiguous function name")

    stage3 = [c for c in all_chunks if _matches(c, name)]
    if len(stage3) == 1:
        return stage3[0]
    if len(stage3) > 1:
        in_file = [c for c in stage3 if c.file == top_file]
        if len(in_file) == 1:
            return in_file[0]
        raise ParseError("ambiguous function name")
    raise ParseError(f"function {name} not found in the project")


def extract_and_choose_target(reply: str, ret: RetrievalResult | None, all_chunks: list[Chunk]
                              ) -> tuple[str, Chunk]:
    """extract_function + choose_target in one step."""
    known = {sc.chunk.name for sc in (ret.chunks if ret else [])}
    code, name = extract_function(reply, known)
    return code, choose_target(name, ret, all_chunks)
