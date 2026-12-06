"""Retriever interface and the query text shared by BM25 and vector search (spec 11.5)."""

from __future__ import annotations

import re
import time
from abc import ABC, abstractmethod

from .. import config
from ..datasets.base import Bug
from ..runner import TestResult
from ..types import RetrievalResult, ScoredChunk

_EXC = re.compile(r"^\s*(\w+(Error|Exception)|AssertionError)")


def exception_line(first_failure: str) -> str:
    """Last line matching an exception type, else the last non-empty line."""
    lines = [ln.strip() for ln in (first_failure or "").splitlines() if ln.strip()]
    for ln in reversed(lines):
        if _EXC.match(ln) or (ln.startswith("E ") and _EXC.match(ln[2:])):
            return ln[2:].strip() if ln.startswith("E ") else ln
    return lines[-1] if lines else ""


def build_query(bug: Bug, failure: TestResult | None) -> str:
    """description + exception line + function names from the stack trace frames."""
    from .stacktrace import parse_frames
    text = failure.first_failure if failure else ""
    names = []
    for f in parse_frames(text):
        if f.func not in names and f.func not in ("<module>",):
            names.append(f.func)
    return f"{bug.description}\n{exception_line(text)}\n{' '.join(names)}".strip()


class Retriever(ABC):
    """Returns at most TOP_K ranked chunks for a bug."""

    name = "base"

    def __init__(self, top_k: int | None = None) -> None:
        self.top_k = top_k or config.TOP_K

    def retrieve(self, bug: Bug, failure: TestResult | None, index) -> RetrievalResult:
        """Time the ranking and wrap it in a RetrievalResult."""
        start = time.monotonic()
        query = build_query(bug, failure)
        chunks = self.rank(bug, failure, index, query)[: self.top_k]
        for r, c in enumerate(chunks, 1):
            c.rank = r
        return RetrievalResult(self.name, query, chunks, round(time.monotonic() - start, 3))

    @abstractmethod
    def rank(self, bug: Bug, failure: TestResult | None, index, query: str
             ) -> list[ScoredChunk]:
        """Ranked chunks (best first)."""
