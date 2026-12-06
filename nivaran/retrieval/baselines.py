"""Baseline retrievers: B0 none, B1 whole file, B2 plain RAG, and the Oracle (spec 11.5)."""

from __future__ import annotations

from pathlib import Path

from .. import config
from ..types import Chunk, ScoredChunk
from .base import Retriever
from .stacktrace import trace_ranking


class NoRetrieval(Retriever):
    """B0: the LLM gets only the bug report and test output."""

    name = "none"

    def rank(self, bug, failure, index, query):
        return []


class WholeFile(Retriever):
    """B1: one pseudo-chunk holding the whole file of the innermost project frame
    (else the file of the top BM25 chunk), trimmed around the best chunk if too long."""

    name = "whole_file"

    def rank(self, bug, failure, index, query):
        trace = trace_ranking(bug, failure, index.chunks)
        best: Chunk | None = trace[0].chunk if trace else None
        if best is None:
            hits = index.bm25.search(query, 1)
            best = hits[0].chunk if hits else None
        if best is None:
            return []
        text = (Path(bug.project_dir) / best.file).read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        start, end = 1, len(lines)
        budget = config.CONTEXT_CHAR_BUDGET
        if len(text) > budget:
            # Grow a window around the best chunk until the budget is used.
            start, end = best.start_line, best.end_line
            size = sum(len(ln) + 1 for ln in lines[start - 1:end])
            while size < budget and (start > 1 or end < len(lines)):
                if start > 1:
                    start -= 1
                    size += len(lines[start - 1]) + 1
                if end < len(lines) and size < budget:
                    end += 1
                    size += len(lines[end - 1]) + 1
        src = "\n".join(lines[start - 1:end])
        chunk = Chunk(f"{best.file}::<file>", best.file, "<file>", "file", start, end, src)
        return [ScoredChunk(chunk, 1.0, 1, ["file"])]


class PlainRAG(Retriever):
    """B2: 40-line windows (10 overlap), top-5 by embedding similarity; ignores tree-sitter."""

    name = "plain_rag"

    def rank(self, bug, failure, index, query):
        hits = index.windows.search(query, self.top_k)
        for h in hits:
            h.sources = ["vector"]
        return hits


class Oracle(Retriever):
    """Upper bound: exactly the chunk of bug.buggy_function."""

    name = "oracle"

    def rank(self, bug, failure, index, query):
        if not bug.buggy_function:
            return []
        exact = [c for c in index.chunks if c.qualname == bug.buggy_function
                 and c.kind in ("function", "method")]
        same_file = [c for c in exact if c.file == bug.buggy_file]
        pick = (same_file or exact)[:1]
        return [ScoredChunk(c, 1.0, 1, ["oracle"]) for c in pick]
