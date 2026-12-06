"""Map a traceback to project chunks: innermost project frame first (spec 11.5)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from ..datasets.base import Bug
from ..indexing.chunker import is_test_file
from ..runner import TestResult
from ..types import Chunk, ScoredChunk
from .base import Retriever

_LONG = re.compile(r'File "(.+?)", line (\d+), in (\S+)')
_SHORT = re.compile(r"^(\S+\.py):(\d+): (?:in (\S+))?", re.MULTILINE)


@dataclass
class Frame:
    """One stack frame (outermost first in the order parsed)."""

    file: str
    line: int
    func: str


def parse_frames(text: str) -> list[Frame]:
    """Frames from standard Python tracebacks and pytest's short 'file.py:12: ' format."""
    frames: list[Frame] = []
    for m in _LONG.finditer(text or ""):
        frames.append(Frame(m.group(1), int(m.group(2)), m.group(3)))
    if not frames:
        for m in _SHORT.finditer(text or ""):
            frames.append(Frame(m.group(1), int(m.group(2)), m.group(3) or "?"))
    return frames


def _relative(path: str, project_dir: Path) -> str | None:
    """Project-relative posix path, or None if the file is outside the project."""
    p = path.replace("\\", "/")
    if "site-packages" in p or "/lib/python" in p.lower():
        return None
    candidates = [Path(path)]
    if re.match(r"^[A-Za-z]:", path):
        candidates.append(Path(PureWindowsPath(path)))
    for cand in candidates:
        if cand.is_absolute():
            # Runs happen in a temp copy (.../proj/...), so match by the 'proj/' suffix too.
            if "/proj/" in p:
                return p.split("/proj/", 1)[1]
            try:
                return cand.resolve().relative_to(project_dir.resolve()).as_posix()
            except (ValueError, OSError):
                return None
    rel = p[2:] if p.startswith("./") else p
    return rel if (project_dir / rel).exists() else None


def trace_ranking(bug: Bug, failure: TestResult | None, chunks: list[Chunk]
                  ) -> list[ScoredChunk]:
    """Chunks containing project (non-test) frames; innermost first, deduplicated."""
    if failure is None:
        return []
    project_dir = Path(bug.project_dir)
    by_file: dict[str, list[Chunk]] = {}
    for c in chunks:
        if c.kind in ("function", "method"):
            by_file.setdefault(c.file, []).append(c)
    out: list[ScoredChunk] = []
    seen: set[str] = set()
    frames = parse_frames(failure.first_failure) or parse_frames(failure.output_tail)
    for fr in reversed(frames):
        rel = _relative(fr.file, project_dir)
        if rel is None or is_test_file(rel):
            continue
        for c in by_file.get(rel, []):
            if c.start_line <= fr.line <= c.end_line and c.chunk_id not in seen:
                seen.add(c.chunk_id)
                out.append(ScoredChunk(c, 1.0 / (len(out) + 1), len(out) + 1, ["trace"]))
    return out


class StackTraceRetriever(Retriever):
    """Only the stack-trace ranking (used inside the hybrid retriever and the agent)."""

    name = "stacktrace"

    def rank(self, bug, failure, index, query):
        return trace_ranking(bug, failure, index.chunks)
