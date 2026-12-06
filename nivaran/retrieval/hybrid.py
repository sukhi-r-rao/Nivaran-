"""B3 hybrid retriever: stack trace + BM25 + vectors fused with Reciprocal Rank Fusion."""

from __future__ import annotations

from ..types import ScoredChunk
from .base import Retriever
from .stacktrace import trace_ranking

RRF_K = 60
CANDIDATES = 20


def rrf_fuse(rankings: dict[str, list[ScoredChunk]], k: int | None = None) -> list[ScoredChunk]:
    """score(c) = sum over rankings of 1/(60 + rank).

    Ties: better stack-trace rank, then better BM25 rank, then chunk_id.
    """
    score: dict[str, float] = {}
    ranks: dict[str, dict[str, int]] = {}
    chunk_of: dict[str, ScoredChunk] = {}
    for name, ranking in rankings.items():
        for pos, sc in enumerate(ranking, 1):
            cid = sc.chunk.chunk_id
            if cid in ranks.get(name, {}).keys():
                continue
            score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + pos)
            ranks.setdefault(name, {})[cid] = pos
            chunk_of.setdefault(cid, sc)
    big = 10**9

    def key(cid: str):
        return (-score[cid], ranks.get("trace", {}).get(cid, big),
                ranks.get("bm25", {}).get(cid, big), cid)

    out = []
    for r, cid in enumerate(sorted(score, key=key), 1):
        sources = [n for n in rankings if cid in ranks.get(n, {})]
        out.append(ScoredChunk(chunk_of[cid].chunk, round(score[cid], 6), r, sources))
    return out[:k] if k else out


class Hybrid(Retriever):
    """RRF over the stack-trace ranking, BM25 top-20 and vector top-20; returns top-k."""

    name = "hybrid"

    def __init__(self, top_k: int | None = None, use_vectors: bool = True) -> None:
        super().__init__(top_k)
        self.use_vectors = use_vectors

    def rankings(self, bug, failure, index, query) -> dict[str, list[ScoredChunk]]:
        """The individual rankings that get fused."""
        def keep(hits):  # only functions/methods are repair targets
            return [h for h in hits if h.chunk.kind in ("function", "method")]
        out = {"trace": trace_ranking(bug, failure, index.chunks),
               "bm25": keep(index.bm25.search(query, CANDIDATES * 2))[:CANDIDATES]}
        if self.use_vectors:
            out["vector"] = keep(index.vector.search(query, CANDIDATES * 2))[:CANDIDATES]
        return out

    def rank(self, bug, failure, index, query):
        return rrf_fuse(self.rankings(bug, failure, index, query))
