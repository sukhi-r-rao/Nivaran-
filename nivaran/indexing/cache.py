"""Index cache keyed by project content + embedding model.

Key = SHA-256 over the sorted (relative path, file SHA-256) of indexed files and the
embedding model name. Stored under CACHE_DIR/<key>/: chunks.json, bm25_tokens.json,
vectors.faiss|.npy (and windows.json / windows.faiss|.npy for the B2 plain-RAG baseline).
Vector indexes are built lazily, so BM25-only use never loads the embedding model.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from .. import config
from ..types import Chunk
from .bm25_index import BM25Index
from .chunker import chunk_project, iter_source_files
from .vector_index import VectorIndex, embed_text, index_suffix, load_index, save_index

WINDOW, OVERLAP = 40, 10
_LOCK = threading.Lock()
_MEMO: dict[str, ProjectIndex] = {}


def project_key(project_dir: Path, model_name: str | None = None) -> str:
    """Content hash of the indexed files + embedding model name."""
    project_dir = Path(project_dir)
    h = hashlib.sha256()
    for rel in iter_source_files(project_dir):
        digest = hashlib.sha256((project_dir / rel).read_bytes()).hexdigest()
        h.update(f"{rel}\0{digest}\n".encode())
    h.update((model_name or config.EMBED_MODEL).encode())
    return h.hexdigest()[:32]


def make_windows(project_dir: Path) -> list[Chunk]:
    """40-line windows with 10 lines overlap over every non-test file (B2 baseline)."""
    project_dir = Path(project_dir)
    out: list[Chunk] = []
    step = WINDOW - OVERLAP
    for rel in iter_source_files(project_dir):
        lines = (project_dir / rel).read_text(encoding="utf-8", errors="replace").splitlines()
        if not lines:
            continue
        start = 0
        while True:
            end = min(start + WINDOW, len(lines))
            q = f"lines {start + 1}-{end}"
            out.append(Chunk(f"{rel}::{q}", rel, q, "window", start + 1, end,
                             "\n".join(lines[start:end])))
            if end >= len(lines):
                break
            start += step
    return out


class ProjectIndex:
    """Chunks + BM25 index + (lazy) vector indexes for one project version."""

    def __init__(self, project_dir: Path, key: str, chunks: list[Chunk], bm25: BM25Index,
                 cache_dir: Path, model_name: str) -> None:
        self.project_dir = Path(project_dir)
        self.key = key
        self.chunks = chunks
        self.bm25 = bm25
        self.cache_dir = cache_dir
        self.model_name = model_name
        self._vector: VectorIndex | None = None
        self._windows: VectorIndex | None = None

    def _load_or_build(self, name: str, chunks: list[Chunk], texts: list[str]) -> VectorIndex:
        path = self.cache_dir / f"{name}{index_suffix()}"
        if path.exists():
            return VectorIndex.from_faiss(chunks, load_index(path), self.model_name)
        idx = VectorIndex.build(chunks, self.model_name, texts)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        save_index(idx.index, path)
        return idx

    @property
    def vector(self) -> VectorIndex:
        """Embedding index over chunks (built on first use, then cached on disk)."""
        if self._vector is None:
            self._vector = self._load_or_build(
                "vectors", self.chunks, [embed_text(c) for c in self.chunks])
        return self._vector

    @property
    def windows(self) -> VectorIndex:
        """Embedding index over 40-line windows for the plain-RAG baseline."""
        if self._windows is None:
            wpath = self.cache_dir / "windows.json"
            if wpath.exists():
                wins = [Chunk.from_dict(d) for d in json.loads(wpath.read_text("utf-8"))]
            else:
                wins = make_windows(self.project_dir)
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                wpath.write_text(json.dumps([w.to_dict() for w in wins]), "utf-8")
            self._windows = self._load_or_build(
                "windows", wins, [f"file: {w.file}\n{w.source}" for w in wins])
        return self._windows

    def find(self, name: str) -> list[Chunk]:
        """Chunks matching 'func', 'Class.method' or '{file}::{qualname}' (functions/methods)."""
        if "::" in name:
            return [c for c in self.chunks if c.chunk_id == name]
        return [c for c in self.chunks if c.kind in ("function", "method")
                and (c.qualname == name or ("." not in name and c.name == name
                                            and c.kind == "function"))]


def get_or_build_index(project_dir: Path, model_name: str | None = None,
                       cache_root: Path | None = None) -> ProjectIndex:
    """Load the project's index from cache, or build and store it."""
    model_name = model_name or config.EMBED_MODEL
    key = project_key(project_dir, model_name)
    memo_key = f"{key}|{Path(project_dir).resolve()}"
    with _LOCK:
        if memo_key in _MEMO:
            return _MEMO[memo_key]
        cdir = Path(cache_root or config.CACHE_DIR) / key
        cpath, tpath = cdir / "chunks.json", cdir / "bm25_tokens.json"
        if cpath.exists() and tpath.exists():
            chunks = [Chunk.from_dict(d) for d in json.loads(cpath.read_text("utf-8"))]
            bm25 = BM25Index.build(chunks, json.loads(tpath.read_text("utf-8")))
        else:
            chunks = chunk_project(project_dir)
            bm25 = BM25Index.build(chunks)
            cdir.mkdir(parents=True, exist_ok=True)
            cpath.write_text(json.dumps([c.to_dict() for c in chunks]), "utf-8")
            tpath.write_text(json.dumps(bm25.tokens), "utf-8")
        idx = ProjectIndex(project_dir, key, chunks, bm25, cdir, model_name)
        _MEMO[memo_key] = idx
        return idx


def clear_memo() -> None:
    """Forget in-process indexes (tests)."""
    with _LOCK:
        _MEMO.clear()
