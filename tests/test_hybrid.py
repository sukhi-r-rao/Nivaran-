"""RRF arithmetic and tie-breaking."""

import pytest

from nivaran.retrieval.hybrid import rrf_fuse
from nivaran.types import Chunk, ScoredChunk


def sc(name, rank):
    return ScoredChunk(Chunk(f"m.py::{name}", "m.py", name, "function", 1, 1, ""), 0.0, rank)


def test_rrf_scores():
    fused = rrf_fuse({"trace": [sc("a", 1)], "bm25": [sc("b", 1), sc("a", 2)],
                      "vector": [sc("a", 1), sc("c", 2)]})
    scores = {f.chunk.qualname: f.score for f in fused}
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 62 + 1 / 61, abs=1e-6)
    assert scores["b"] == pytest.approx(1 / 61, abs=1e-6)
    assert scores["c"] == pytest.approx(1 / 62, abs=1e-6)
    assert [f.chunk.qualname for f in fused] == ["a", "b", "c"]
    assert fused[0].rank == 1 and set(fused[0].sources) == {"trace", "bm25", "vector"}


def test_ties_prefer_trace_then_bm25():
    # x: trace rank 1 only; y: bm25 rank 1 only -> equal scores, trace wins.
    fused = rrf_fuse({"trace": [sc("x", 1)], "bm25": [sc("y", 1)]})
    assert [f.chunk.qualname for f in fused] == ["x", "y"]
    # p: bm25 rank 1, q: vector rank 1 -> equal scores, bm25 wins.
    fused = rrf_fuse({"bm25": [sc("p", 1)], "vector": [sc("q", 1)]})
    assert [f.chunk.qualname for f in fused] == ["p", "q"]


def test_top_k_cut():
    fused = rrf_fuse({"bm25": [sc(str(i), i) for i in range(1, 9)]}, k=5)
    assert len(fused) == 5
