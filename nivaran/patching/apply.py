"""Splice a corrected function into its file and produce the unified diff (spec 11.8)."""

from __future__ import annotations

import ast
import difflib
from pathlib import Path

from ..types import Chunk
from .extract import ParseError


def unified_diff(old: str, new: str, path: str) -> str:
    """Unified diff with 3 lines of context and a/ b/ paths."""
    return "".join(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}", n=3))


def _indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _split_imports(code: str) -> tuple[list[str], list[str], bool]:
    """(import source lines, function lines, function has decorators)."""
    tree = ast.parse(code)
    lines = code.splitlines()
    imports, func_start, has_deco = [], None, False
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(ast.get_source_segment(code, node) or "")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            has_deco = bool(node.decorator_list)
            func_start = (node.decorator_list[0].lineno if has_deco else node.lineno)
            break
    if func_start is None:
        raise ParseError("no function definition in the code block")
    return imports, lines[func_start - 1:], has_deco


def _insert_imports(lines: list[str], imports: list[str], text: str) -> list[str]:
    """Add import lines missing from the file after its last top-level import."""
    existing = {ln.strip() for ln in lines}
    missing = [imp for imp in imports if imp.strip() and imp.strip() not in existing]
    if not missing:
        return lines
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    pos = 0
    if tree is not None:
        body = tree.body
        top_imports = [n for n in body if isinstance(n, (ast.Import, ast.ImportFrom))]
        if top_imports:
            pos = max(n.end_lineno for n in top_imports)
        elif body and isinstance(body[0], ast.Expr) and isinstance(
                getattr(body[0], "value", None), ast.Constant):
            pos = body[0].end_lineno  # after the module docstring
    return lines[:pos] + missing + lines[pos:]


def splice(original: str, chunk: Chunk, new_code: str) -> str:
    """Replace chunk lines in `original` with new_code, re-indented; returns the new text."""
    lines = original.splitlines()
    old = lines[chunk.start_line - 1: chunk.end_line]
    if not old:
        raise ParseError(f"function {chunk.qualname} has no lines in {chunk.file}")
    try:
        imports, func, has_deco = _split_imports(new_code)
    except SyntaxError as e:
        raise ParseError(f"syntax error: {e.msg}") from None
    indent = _indent_of(old[0])
    if not has_deco:
        # Keep the original decorators (every line before the def line).
        decorators = []
        for ln in old:
            if ln.lstrip().startswith(("def ", "async def ")):
                break
            decorators.append(ln)
        func = [ln[len(indent):] if ln.startswith(indent) else ln.lstrip()
                for ln in decorators] + func
    body = [(indent + ln) if ln.strip() else "" for ln in func]
    new_lines = lines[: chunk.start_line - 1] + body + lines[chunk.end_line:]
    new_lines = _insert_imports(new_lines, imports, original)
    result = "\n".join(new_lines)
    if original.endswith("\n"):
        result += "\n"
    return result


def apply_patch(project_dir: Path, chunk: Chunk, new_code: str,
                original: str | None = None) -> tuple[str, str]:
    """(new_file_text, unified_diff). Empty diff raises ParseError('no change')."""
    if original is None:
        original = (Path(project_dir) / chunk.file).read_text(encoding="utf-8")
    new_text = splice(original, chunk, new_code)
    diff = unified_diff(original, new_text, chunk.file)
    if not diff:
        raise ParseError("no change")
    return new_text, diff


def apply_unified_diff(text: str, diff: str) -> str:
    """Apply a unified diff (single file) to text. Raises ValueError if it does not match."""
    import re
    src = text.splitlines()
    out: list[str] = []
    pos = 0
    lines = diff.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", lines[i])
        i += 1
        if not m:
            continue
        start = int(m.group(1)) - 1 if int(m.group(2) or 1) else int(m.group(1))
        out.extend(src[pos:start])
        pos = start
        while i < len(lines) and not lines[i].startswith("@@"):
            ln = lines[i]
            if ln.startswith("\\"):
                pass
            elif ln.startswith("-"):
                if pos >= len(src) or src[pos] != ln[1:]:
                    raise ValueError(f"diff does not match at line {pos + 1}")
                pos += 1
            elif ln.startswith("+"):
                out.append(ln[1:])
            else:
                ctx = ln[1:] if ln.startswith(" ") else ln
                if pos >= len(src) or src[pos] != ctx:
                    raise ValueError(f"diff context does not match at line {pos + 1}")
                out.append(ctx)
                pos += 1
            i += 1
    out.extend(src[pos:])
    result = "\n".join(out)
    return result + "\n" if text.endswith("\n") else result
