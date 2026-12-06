"""Common bug record used by every dataset (QuixBugs, BugsInPy, planted bugs)."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

from .. import config


@dataclass
class Bug:
    bug_id: str                 # e.g. "quixbugs/gcd"
    dataset: str                # "quixbugs" | "bugsinpy" | "planted"
    project_dir: Path           # root the tests run from
    buggy_file: str             # path of the buggy file, relative to project_dir
    buggy_src: str              # original buggy source
    fixed_src: str | None       # developer fix (ground truth), if known
    test_cmd: list[str]         # pytest args, relative to project_dir
    description: str = ""       # bug report text given to the LLM
    buggy_function: str | None = None  # ground-truth location, for Recall@k
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """JSON-safe dict (sources omitted; they are large and reproducible)."""
        return {"bug_id": self.bug_id, "dataset": self.dataset,
                "project_dir": str(self.project_dir), "buggy_file": self.buggy_file,
                "test_cmd": list(self.test_cmd), "description": self.description,
                "buggy_function": self.buggy_function, "meta": dict(self.meta)}

    @property
    def gold_diff(self) -> str:
        if self.fixed_src is None:
            return ""
        return "".join(
            difflib.unified_diff(
                self.buggy_src.splitlines(keepends=True),
                self.fixed_src.splitlines(keepends=True),
                fromfile=f"a/{self.buggy_file}",
                tofile=f"b/{self.buggy_file}",
            )
        )


def verified_ids(dataset: str) -> set[str] | None:
    """Bug ids listed in data/<dataset>_verified.txt, or None if the file does not exist."""
    path = config.DATA_DIR / f"{dataset}_verified.txt"
    if not path.exists():
        return None
    return {ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()}


def filter_verified(bugs: list[Bug], dataset: str) -> list[Bug]:
    """Keep only verified bugs (all bugs if no verified list exists yet)."""
    ids = verified_ids(dataset)
    return bugs if ids is None else [b for b in bugs if b.bug_id in ids]
