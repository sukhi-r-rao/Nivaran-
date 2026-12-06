"""The six Debug Agent tools (spec 11.10). They share one working copy: the original
project plus at most one patched function."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .. import config, sandbox
from ..datasets.base import Bug
from ..indexing.chunker import chunk_file
from ..patching.apply import apply_patch
from ..patching.extract import ParseError, extract_function
from ..retrieval.hybrid import Hybrid
from ..runner import PASS, TestResult, make_workdir, run_tests, write_files
from ..types import Chunk

TEST_CHARS, SNIPPET_CHARS = 2500, 2000


class ToolError(Exception):
    """A tool call that cannot be carried out; the message is the observation."""


class AgentTools:
    """Tool implementations over a bug, its index and the agent's working copy."""

    def __init__(self, bug: Bug, index, failure: TestResult,
                 extra_tests: dict[str, str] | None = None, use_vectors: bool = True) -> None:
        self.bug, self.index, self.failure = bug, index, failure
        self.extra_tests = dict(extra_tests or {})
        self.use_vectors = use_vectors
        self.target: Chunk | None = None       # the one function the agent may patch
        self.new_text: str | None = None       # patched file text
        self.diff: str = ""
        self.tests_passed_after_patch = False
        self.last_test: TestResult | None = None

    # ---- helpers -------------------------------------------------------------------
    def current_text(self, rel: str) -> str:
        """File text as it is NOW (including the agent's patch)."""
        if self.target is not None and rel == self.target.file and self.new_text is not None:
            return self.new_text
        return (Path(self.bug.project_dir) / rel).read_text(encoding="utf-8", errors="replace")

    def _resolve(self, name: str) -> Chunk:
        name = name.strip()
        matches = self.index.find(name)
        if not matches:
            raise ToolError(f"No function named {name!r}. Use search_code to find it.")
        if len(matches) > 1:
            listing = "\n".join(c.chunk_id for c in matches)
            raise ToolError(f"Several functions match {name!r}; be specific, use one of:\n"
                            f"{listing}")
        return matches[0]

    # ---- tools ---------------------------------------------------------------------
    def search_code(self, query: str, k: int = 5) -> str:
        """Hybrid retrieval (stack trace + BM25 + vectors) with the agent's query."""
        retr = Hybrid(top_k=k, use_vectors=self.use_vectors)
        try:
            hits = retr.rank(self.bug, self.failure, self.index, query)[:k]
        except (OSError, RuntimeError, ValueError) as e:
            # No silent fallback to BM25-only: that would change the B5/B5+ signal.
            raise ToolError(f"search_code failed: {type(e).__name__}: {e}") from e
        if not hits:
            return "No matching functions."
        out = []
        for r, h in enumerate(hits, 1):
            c = h.chunk
            head = "\n".join("    " + ln for ln in c.source.splitlines()[:3])
            out.append(f"{r}. {c.file}:{c.start_line}-{c.end_line} {c.qualname} "
                       f"({h.score:.4f})\n{head}")
        return "\n".join(out)

    def read_function(self, name: str) -> str:
        """Current source of a function with line numbers."""
        chunk = self._resolve(name)
        text = self.current_text(chunk.file)
        if self.target is not None and chunk.chunk_id == self.target.chunk_id:
            fresh = [c for c in chunk_file(chunk.file, text) if c.qualname == chunk.qualname]
            chunk = fresh[0] if fresh else chunk
        lines = text.splitlines()[chunk.start_line - 1:chunk.end_line]
        body = "\n".join(f"{chunk.start_line + i:5d} | {ln}" for i, ln in enumerate(lines))
        return f"{chunk.file}::{chunk.qualname}\n{body}"

    def run_tests(self) -> str:
        """Run the bug's tests (+ kept repro test) on the working copy."""
        res = run_tests(self.bug, self.new_text, extra_tests=self.extra_tests or None,
                        target_file=self.target.file if self.target else None)
        self.last_test = res
        self.tests_passed_after_patch = self.target is not None and res.status == PASS
        first = (res.first_failure or "")[-TEST_CHARS:]
        return (f"status: {res.status}\npassed: {res.passed}  failed: {res.failed}  "
                f"errors: {res.errors}\n" + (f"first failure:\n{first}" if first else ""))

    def run_snippet(self, code: str) -> str:
        """Run Python code against the working copy, in the Docker sandbox (10 s timeout).

        Model-written code never runs on the host: without Docker this tool is refused.
        """
        if not sandbox.available():
            raise ToolError("run_snippet is unavailable because the Docker sandbox is not "
                            "running. Use read_function, search_code or run_tests instead.")
        with tempfile.TemporaryDirectory(prefix="nivaran_snip_") as tmp:
            work = make_workdir(Path(self.bug.project_dir), Path(tmp))
            files = {"_nivaran_snippet.py": code}
            if self.target is not None and self.new_text is not None:
                files[self.target.file] = self.new_text
            write_files(work, files)
            rc, out, timed_out = sandbox.run_python(work, "_nivaran_snippet.py",
                                                    sandbox.image_for(self.bug),
                                                    config.SNIPPET_TIMEOUT_S)
        if timed_out:
            return f"timeout after {config.SNIPPET_TIMEOUT_S}s\n{out[-SNIPPET_CHARS:]}"
        return f"exit code: {rc}\noutput:\n{out[-SNIPPET_CHARS:]}"

    def write_patch(self, function: str, code: str) -> str:
        """Replace one function (same rules as the pipeline); only one function per run."""
        chunk = self._resolve(function)
        if self.target is not None and chunk.chunk_id != self.target.chunk_id:
            raise ToolError(f"Only one function may be patched per run; you already patched "
                            f"{self.target.chunk_id}. Rewrite that one instead.")
        reply = code if "```" in code else f"```python\n{code}\n```"
        try:
            new_code, _ = extract_function(reply, {chunk.name})
            new_text, diff = apply_patch(self.bug.project_dir, chunk, new_code)
        except ParseError as e:
            raise ToolError(f"Patch not applied: {e}") from None
        self.target, self.new_text, self.diff = chunk, new_text, diff
        self.tests_passed_after_patch = False
        return f"Patch applied to {chunk.chunk_id}. Current diff:\n{diff}"

    def can_finish(self) -> str | None:
        """None if finish() is allowed, else the reason it is not."""
        if self.target is None:
            return "You have not patched any function yet."
        if not self.tests_passed_after_patch:
            return "Call run_tests() after your last write_patch and make it pass first."
        return None

    def dispatch(self, tool: str, args: dict) -> str:
        """Run one tool by name (finish is handled by the agent loop)."""
        fn = {"search_code": self.search_code, "read_function": self.read_function,
              "run_tests": self.run_tests, "run_snippet": self.run_snippet,
              "write_patch": self.write_patch}[tool]
        return fn(**args)
