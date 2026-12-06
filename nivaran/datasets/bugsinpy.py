"""BugsInPy real-project bugs (spec 11.2.2). Tests run in Docker with --network none.

scripts/setup_bugsinpy.py checks out each candidate bug, builds one image per project,
verifies it, and writes data/bugsinpy/bugs.yaml; this loader only reads that file.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .. import config
from .base import Bug, filter_verified

BUGSINPY_DIR = config.DATA_DIR / "bugsinpy"
BUGS_YAML = BUGSINPY_DIR / "bugs.yaml"


def read_specs(path: Path | None = None) -> list[dict]:
    """Entries written by setup_bugsinpy.py."""
    path = Path(path or BUGS_YAML)
    if not path.exists():
        return []
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def to_bug(spec: dict) -> Bug:
    """Bug record; meta['docker_image'] makes runner.run_tests use the DockerRunner."""
    project = Path(spec["project_dir"])
    if not project.is_absolute():
        project = config.ROOT / project
    rel = spec["buggy_file"]
    fixed = spec.get("fixed_file")
    return Bug(
        bug_id=spec["bug_id"], dataset="bugsinpy", project_dir=project, buggy_file=rel,
        buggy_src=(project / rel).read_text(encoding="utf-8"),
        fixed_src=Path(fixed).read_text(encoding="utf-8") if fixed else None,
        test_cmd=list(spec["test_cmd"]), description=spec["description"],
        buggy_function=spec.get("buggy_function"),
        meta={"docker_image": spec["docker_image"], "python_version": spec["python_version"],
              "project": spec["project"], "bug_number": spec["bug_number"]},
    )


def load(verified_only: bool = True) -> list[Bug]:
    """BugsInPy bugs listed in data/bugsinpy_verified.txt."""
    bugs = [to_bug(s) for s in read_specs()]
    return filter_verified(bugs, "bugsinpy") if verified_only else bugs
