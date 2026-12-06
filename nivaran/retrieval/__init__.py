"""Retrievers: stack trace, baselines (B0/B1/B2/Oracle) and hybrid (B3)."""

from __future__ import annotations

from .base import Retriever
from .baselines import NoRetrieval, Oracle, PlainRAG, WholeFile
from .hybrid import Hybrid

RETRIEVERS = {"none": NoRetrieval, "whole_file": WholeFile, "plain_rag": PlainRAG,
              "hybrid": Hybrid, "oracle": Oracle}


def get_retriever(name: str, top_k: int | None = None) -> Retriever:
    """Retriever by config name: none | whole_file | plain_rag | hybrid | oracle."""
    if name not in RETRIEVERS:
        raise ValueError(f"unknown retriever {name!r}; choose from {sorted(RETRIEVERS)}")
    return RETRIEVERS[name](top_k)


__all__ = [
    "RETRIEVERS",
    "Hybrid",
    "NoRetrieval",
    "Oracle",
    "PlainRAG",
    "Retriever",
    "WholeFile",
    "get_retriever",
]
