"""Keyword retrieval over chunks with BM25Okapi (k1=1.5, b=0.75)."""

from __future__ import annotations

import re

from ..types import Chunk, ScoredChunk

STOPWORDS = {"def", "return", "self", "if", "else", "for", "in", "import", "from", "class",
             "and", "or", "not", "none", "true", "false", "pass", "while", "with", "as"}
_SPLIT = re.compile(r"[^A-Za-z0-9]+")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def tokenize(text: str) -> list[str]:
    """Split on non-alphanumerics, then camelCase/snake_case parts; keep whole + parts.

    Lowercased; drops 1-character tokens and Python keywords from STOPWORDS.
    """
    out: list[str] = []
    for ident in re.split(r"[^A-Za-z0-9_]+", text):
        if not ident:
            continue
        pieces = [p for p in _SPLIT.split(ident) if p]  # snake_case parts
        parts: list[str] = []
        for p in pieces:
            camel = _CAMEL.findall(p)
            parts.extend(camel if len(camel) > 1 else [p])
        words = [ident.strip("_")] + (pieces if len(pieces) > 1 else []) + parts
        seen: set[str] = set()
        for w in words:
            w = w.lower()
            if len(w) <= 1 or w in STOPWORDS or w in seen:
                continue
            seen.add(w)
            out.append(w)
    return out


def doc_text(chunk: Chunk) -> str:
    """Text indexed for a chunk: file path + qualname + source."""
    return f"{chunk.file}\n{chunk.qualname}\n{chunk.source}"


class BM25Index:
    """BM25 over chunk documents."""

    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self.tokens: list[list[str]] = []
        self._bm25 = None

    @classmethod
    def build(cls, chunks: list[Chunk], tokens: list[list[str]] | None = None) -> BM25Index:
        """Build the index; pass cached tokens to skip tokenization."""
        from rank_bm25 import BM25Okapi
        idx = cls()
        idx.chunks = list(chunks)
        idx.tokens = tokens if tokens is not None else [tokenize(doc_text(c)) for c in chunks]
        if idx.chunks:
            idx._bm25 = BM25Okapi([t or ["_empty_"] for t in idx.tokens], k1=1.5, b=0.75)
        return idx

    def search(self, query: str, k: int = 20) -> list[ScoredChunk]:
        """Top-k chunks by BM25 score (chunks with score 0 are dropped)."""
        if self._bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        scores = self._bm25.get_scores(q)
        qset = set(q)
        hits = [i for i in range(len(scores)) if qset & set(self.tokens[i])]
        order = sorted(hits, key=lambda i: (-scores[i], i))[:k]
        return [ScoredChunk(self.chunks[i], float(scores[i]), r + 1, ["bm25"])
                for r, i in enumerate(order)]
