"""Split a Python project into function / method / class / module chunks with tree-sitter.

Rules (spec 11.4): one chunk per top-level function, per method of a top-level class,
per class (header + class-level statements without method bodies) and per file
(<module>: imports and top-level statements). Nested functions stay in their parent.
Decorators belong to the chunk they decorate. Line numbers are 1-based, inclusive.
Broken files still yield the chunks tree-sitter recovers.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from ..types import Chunk

SKIP_DIRS = {".git", ".venv", "venv", "env", "build", "dist", "__pycache__", "site-packages",
             "node_modules", "tests", "test",
             # QuixBugs: gold fixes and tests are not repair targets.
             "correct_python_programs", "python_testcases"}


@lru_cache(maxsize=1)
def _parser():
    import tree_sitter_python as tspy
    from tree_sitter import Language, Parser
    return Parser(Language(tspy.language()))


def is_test_file(rel: str) -> bool:
    """True for test files and anything under a tests/ or test/ directory."""
    parts = rel.replace("\\", "/").split("/")
    name = parts[-1]
    if name.startswith("test_") and name.endswith(".py"):
        return True
    if name.endswith("_test.py") or name == "conftest.py":
        return True
    return any(p in ("tests", "test") for p in parts[:-1])


def iter_source_files(project_dir: Path) -> list[str]:
    """Relative (forward-slash) paths of all non-test .py files, sorted."""
    project_dir = Path(project_dir)
    out: list[str] = []
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(files):
            if not f.endswith(".py"):
                continue
            rel = Path(root, f).relative_to(project_dir).as_posix()
            if not is_test_file(rel):
                out.append(rel)
    return out


def _lines(text: str, start: int, end: int) -> str:
    """Exact text of 1-based inclusive lines start..end."""
    return "\n".join(text.splitlines()[start - 1:end])


def _definition(node):
    """(inner definition node, outer node incl. decorators) or (None, None)."""
    if node.type == "decorated_definition":
        inner = node.child_by_field_name("definition")
        return inner, node
    if node.type in ("function_definition", "class_definition"):
        return node, node
    return None, None


def _name(node) -> str:
    n = node.child_by_field_name("name")
    return n.text.decode("utf-8", "replace") if n is not None else "<anonymous>"


def _top_level_nodes(root):
    """Top-level statements, descending into ERROR nodes so broken files still yield chunks."""
    for child in root.children:
        if child.type == "ERROR":
            yield from _top_level_nodes(child)
        else:
            yield child


def chunk_file(rel: str, text: str) -> list[Chunk]:
    """Chunks of one source file."""
    tree = _parser().parse(text.encode("utf-8"))
    chunks: list[Chunk] = []
    covered: set[int] = set()
    module_lines: set[int] = set()

    def add(qual: str, kind: str, s: int, e: int, src: str | None = None) -> None:
        chunks.append(Chunk(f"{rel}::{qual}", rel, qual, kind, s, e,
                            src if src is not None else _lines(text, s, e)))

    for node in _top_level_nodes(tree.root_node):
        inner, outer = _definition(node)
        if inner is None:
            if node.type not in ("comment",):
                module_lines.update(range(node.start_point[0] + 1, node.end_point[0] + 2))
            continue
        s, e = outer.start_point[0] + 1, outer.end_point[0] + 1
        covered.update(range(s, e + 1))
        if inner.type == "function_definition":
            add(_name(inner), "function", s, e)
            continue
        cls = _name(inner)
        method_lines: set[int] = set()
        body = inner.child_by_field_name("body")
        for member in (body.children if body is not None else []):
            m_inner, m_outer = _definition(member)
            if m_inner is None or m_inner.type != "function_definition":
                continue
            ms, me = m_outer.start_point[0] + 1, m_outer.end_point[0] + 1
            method_lines.update(range(ms, me + 1))
            add(f"{cls}.{_name(m_inner)}", "method", ms, me)
        all_lines = text.splitlines()
        header = [all_lines[i - 1] for i in range(s, e + 1)
                  if i not in method_lines and i - 1 < len(all_lines)]
        add(cls, "class", s, e, "\n".join(header))

    module_lines -= covered
    all_lines = text.splitlines()
    mod = sorted(i for i in module_lines if 0 < i <= len(all_lines))
    if mod and any(all_lines[i - 1].strip() for i in mod):
        add("<module>", "module", mod[0], mod[-1], "\n".join(all_lines[i - 1] for i in mod))
    return chunks


def chunk_project(project_dir: Path) -> list[Chunk]:
    """All chunks of all non-test Python files under project_dir. Never raises on bad files."""
    project_dir = Path(project_dir)
    chunks: list[Chunk] = []
    for rel in iter_source_files(project_dir):
        try:
            text = (project_dir / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        try:
            chunks.extend(chunk_file(rel, text))
        except Exception:
            continue
    return chunks
