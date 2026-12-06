"""Records shared across Nivaran (Section 10.2). Every record has to_dict() for logging."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .runner import TestResult


@dataclass
class Chunk:
    """One function / method / class header / module body cut out of a source file."""

    chunk_id: str          # "{file}::{qualname}"
    file: str              # path relative to the project root, forward slashes
    qualname: str          # "func" | "Class.method" | "Class" | "<module>"
    kind: str              # function | method | class | module | window | file
    start_line: int        # 1-based, inclusive
    end_line: int          # 1-based, inclusive
    source: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Chunk:
        return cls(**d)

    @property
    def name(self) -> str:
        """Last part of the qualname (the bare function name)."""
        return self.qualname.split(".")[-1]


@dataclass
class ScoredChunk:
    """A chunk with its retrieval score and rank."""

    chunk: Chunk
    score: float
    rank: int                                   # 1-based
    sources: list[str] = field(default_factory=list)  # trace | bm25 | vector

    def to_dict(self) -> dict:
        return {"chunk": self.chunk.to_dict(), "score": self.score, "rank": self.rank,
                "sources": list(self.sources)}

    @classmethod
    def from_dict(cls, d: dict) -> ScoredChunk:
        return cls(Chunk.from_dict(d["chunk"]), d["score"], d["rank"], list(d.get("sources", [])))


@dataclass
class RetrievalResult:
    """Ranked chunks returned by one retriever for one bug."""

    method: str
    query: str
    chunks: list[ScoredChunk]
    seconds: float

    def to_dict(self) -> dict:
        return {"method": self.method, "query": self.query, "seconds": self.seconds,
                "chunks": [c.to_dict() for c in self.chunks]}

    @classmethod
    def from_dict(cls, d: dict) -> RetrievalResult:
        return cls(d["method"], d["query"], [ScoredChunk.from_dict(c) for c in d["chunks"]],
                   d["seconds"])


@dataclass
class LLMResponse:
    """One LLM completion with its token and latency accounting."""

    text: str
    prompt_tokens: int
    completion_tokens: int
    seconds: float
    model: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Attempt:
    """One pipeline attempt: prompt, reply, patch and test result."""

    index: int
    prompt: str
    response: LLMResponse | None
    target: str | None = None
    diff: str = ""
    parse_error: str | None = None
    test: TestResult | None = None

    def to_dict(self) -> dict:
        return {"index": self.index, "prompt": self.prompt,
                "response": self.response.to_dict() if self.response else None,
                "target": self.target, "diff": self.diff, "parse_error": self.parse_error,
                "test": self.test.to_dict() if self.test else None}

    @property
    def explanation(self) -> str:
        """The 'Explanation:' line from the LLM reply, if any."""
        if not self.response:
            return ""
        for line in self.response.text.splitlines():
            if line.strip().lower().startswith("explanation:"):
                return line.strip()[len("explanation:"):].strip()
        return ""


@dataclass
class AgentStep:
    """One ReAct step of the Debug Agent."""

    index: int
    thought: str
    tool: str
    args: dict[str, Any]
    observation: str
    valid: bool
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    raw: str = ""  # the model's raw reply

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RepairResult:
    """Everything Nivaran knows about one repair run of one bug."""

    bug_id: str
    config_name: str
    status: str = "error"            # pass | fail | error | timeout
    final_diff: str = ""
    attempts: list[Attempt] = field(default_factory=list)
    agent_steps: list[AgentStep] = field(default_factory=list)
    retrieval: RetrievalResult | None = None
    repro_test: str | None = None
    reviewer: dict | None = None
    fallback: bool = False
    llm_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    error: str | None = None
    target: str | None = None        # chunk_id of the patched function
    failure: TestResult | None = None  # the reproduced failure on buggy code
    agent_error: str | None = None   # why the agent failed (before fallback)

    def count(self, resp: LLMResponse) -> None:
        """Add one LLM call to the totals."""
        self.llm_calls += 1
        self.tokens_in += resp.prompt_tokens
        self.tokens_out += resp.completion_tokens

    def to_dict(self) -> dict:
        return {
            "bug_id": self.bug_id, "config_name": self.config_name, "status": self.status,
            "final_diff": self.final_diff, "attempts": [a.to_dict() for a in self.attempts],
            "agent_steps": [s.to_dict() for s in self.agent_steps],
            "retrieval": self.retrieval.to_dict() if self.retrieval else None,
            "repro_test": self.repro_test, "reviewer": self.reviewer, "fallback": self.fallback,
            "llm_calls": self.llm_calls, "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out, "seconds": round(self.seconds, 2),
            "error": self.error, "target": self.target,
            "failure": self.failure.to_dict() if self.failure else None,
            "agent_error": self.agent_error,
        }
