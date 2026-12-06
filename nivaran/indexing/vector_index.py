"""Semantic retrieval: code embeddings (Ollama or sentence-transformers) + FAISS IndexFlatIP.

If the FAISS native library cannot be loaded (e.g. Windows Application Control blocks the
DLL), an exact NumPy inner-product index is used instead; IndexFlatIP is an exact search,
so the ranking is identical. See docs/DECISIONS.md.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from .. import config
from ..types import Chunk, ScoredChunk

BATCH_SIZE = 16
MAX_TOKENS = 1024


@lru_cache(maxsize=1)
def faiss_module():
    """The faiss module, or None when its native library cannot be loaded."""
    try:
        import faiss
        return faiss
    except ImportError:
        return None


class NumpyFlatIP:
    """Exact inner-product index with the subset of the faiss.IndexFlatIP API we use."""

    def __init__(self, dim: int) -> None:
        self.vecs = np.zeros((0, dim), dtype="float32")

    def add(self, vecs: np.ndarray) -> None:
        self.vecs = np.vstack([self.vecs, np.asarray(vecs, dtype="float32")])

    def search(self, q: np.ndarray, k: int):
        scores = np.asarray(q, dtype="float32") @ self.vecs.T
        order = np.argsort(-scores, axis=1, kind="stable")[:, :k]
        return np.take_along_axis(scores, order, axis=1), order


def new_index(dim: int):
    """A FAISS IndexFlatIP, or the NumPy equivalent."""
    faiss = faiss_module()
    return faiss.IndexFlatIP(dim) if faiss else NumpyFlatIP(dim)


def index_suffix() -> str:
    """File suffix of saved indexes for the active backend."""
    return ".faiss" if faiss_module() else ".npy"


def save_index(index, path) -> None:
    faiss = faiss_module()
    if faiss and not isinstance(index, NumpyFlatIP):
        faiss.write_index(index, str(path))
    else:
        with open(path, "wb") as f:
            np.save(f, index.vecs)


def load_index(path):
    faiss = faiss_module()
    if faiss and str(path).endswith(".faiss"):
        return faiss.read_index(str(path))
    vecs = np.load(path)
    idx = NumpyFlatIP(vecs.shape[1])
    idx.vecs = vecs
    return idx


# Qwen3-Embedding expects an instruction on queries (not on documents).
QUERY_INSTRUCTION = ("Instruct: Given a bug report and error message, retrieve the Python "
                     "code that contains the bug\nQuery: ")


@lru_cache(maxsize=2)
def get_model(name: str | None = None):
    """Load a sentence-transformers model once per process."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(name or config.EMBED_MODEL, trust_remote_code=True)
    model.max_seq_length = MAX_TOKENS
    return model


def embed_text(chunk: Chunk) -> str:
    """Text embedded for a chunk."""
    return f"file: {chunk.file}\nname: {chunk.qualname}\n{chunk.source}"


def _normalise(vecs) -> np.ndarray:
    vecs = np.asarray(vecs, dtype="float32")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    return vecs / np.where(norms == 0, 1, norms)


def _ollama_embed(texts: list[str], model: str) -> np.ndarray:
    """Embeddings from the local Ollama server (/api/embed), truncated to MAX_TOKENS."""
    import requests
    out = []
    for i in range(0, len(texts), BATCH_SIZE):
        r = requests.post(f"{config.OLLAMA_HOST.rstrip('/')}/api/embed",
                          json={"model": model, "input": texts[i:i + BATCH_SIZE],
                                "truncate": True, "options": {"num_ctx": MAX_TOKENS}},
                          timeout=config.LLM_TIMEOUT_S)
        if r.status_code == 404:
            raise RuntimeError(f"Ollama embedding model {model!r} not found; run "
                               f"`ollama pull {model}`.")
        r.raise_for_status()
        out.extend(r.json()["embeddings"])
    return _normalise(out)


def embed(texts: list[str], model_name: str | None = None, query: bool = False) -> np.ndarray:
    """L2-normalised float32 embeddings, truncated to MAX_TOKENS tokens."""
    if not texts:
        return np.zeros((0, 1), dtype="float32")
    name = model_name or config.EMBED_MODEL
    if config.EMBED_BACKEND == "ollama":
        if query and "qwen3-embedding" in name:
            texts = [QUERY_INSTRUCTION + t for t in texts]
        return _ollama_embed(texts, name)
    vecs = get_model(name).encode(texts, batch_size=BATCH_SIZE, show_progress_bar=False,
                                  convert_to_numpy=True, normalize_embeddings=True)
    return np.asarray(vecs, dtype="float32")


class VectorIndex:
    """FAISS inner-product index over normalised chunk embeddings."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or config.EMBED_MODEL
        self.chunks: list[Chunk] = []
        self.index = None

    @classmethod
    def build(cls, chunks: list[Chunk], model_name: str | None = None,
              texts: list[str] | None = None) -> VectorIndex:
        """Embed chunks (or the given texts, one per chunk) and build the index."""
        idx = cls(model_name)
        idx.chunks = list(chunks)
        vecs = embed(texts if texts is not None else [embed_text(c) for c in chunks],
                     idx.model_name)
        idx.index = new_index(vecs.shape[1])
        if len(vecs):
            idx.index.add(vecs)
        return idx

    @classmethod
    def from_faiss(cls, chunks: list[Chunk], index, model_name: str | None = None
                   ) -> VectorIndex:
        """Wrap a loaded index (from the cache)."""
        idx = cls(model_name)
        idx.chunks, idx.index = list(chunks), index
        return idx

    def search(self, query: str, k: int = 20) -> list[ScoredChunk]:
        """Top-k chunks by cosine similarity to the query."""
        if self.index is None or not self.chunks:
            return []
        q = embed([query], self.model_name, query=True)
        scores, ids = self.index.search(q, min(k, len(self.chunks)))
        return [ScoredChunk(self.chunks[i], float(s), r + 1, ["vector"])
                for r, (s, i) in enumerate(zip(scores[0], ids[0])) if i >= 0]
