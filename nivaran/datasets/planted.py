"""Planted bugs (spec 11.2.3): bugs inserted into recent open-source projects.

data/planted/bugs.yaml lists each bug as a unified diff against a clean commit.
Clean clones live in data/planted/repos/<project>/ and each buggy copy in
data/planted/buggy/<project>-<nn>/ (created by scripts/verify_planted.py or on load).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import yaml

from .. import config
from .base import Bug, filter_verified

PLANTED_DIR = config.DATA_DIR / "planted"
BUGS_YAML = PLANTED_DIR / "bugs.yaml"


def read_specs(path: Path | None = None) -> list[dict]:
    """The entries of bugs.yaml (empty list if the file has none)."""
    path = Path(path or BUGS_YAML)
    if not path.exists():
        return []
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def repo_dir(spec: dict) -> Path:
    """Clean clone of the project at the recorded commit."""
    return PLANTED_DIR / "repos" / spec["project"]


def buggy_dir(spec: dict) -> Path:
    """Folder that holds the buggy copy of the project for one bug."""
    return PLANTED_DIR / "buggy" / spec["bug_id"].split("/", 1)[1]


def ensure_clone(spec: dict) -> Path:
    """Clone repo_url and check out the clean commit (once per project)."""
    dest = repo_dir(spec)
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        # LF line endings on every OS, so bug_diff applies byte-for-byte.
        subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", spec["repo_url"],
                        str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", spec["commit"]], check=True)
    return dest


def materialize(spec: dict, force: bool = False) -> Path:
    """Copy the clean project and apply bug_diff; returns the buggy project folder."""
    dest = buggy_dir(spec)
    if dest.exists() and not force:
        return dest
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(ensure_clone(spec), dest, ignore=shutil.ignore_patterns(".git"))
    diff_file = dest.parent / f".{dest.name}.diff"
    diff_file.write_text(spec["bug_diff"], encoding="utf-8", newline="\n")
    r = subprocess.run(["git", "apply", "-p1", "--unsafe-paths", str(diff_file.resolve())],
                       cwd=dest, capture_output=True, text=True)
    diff_file.unlink(missing_ok=True)
    if r.returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError(f"{spec['bug_id']}: bug_diff does not apply: {r.stderr.strip()}")
    return dest


def to_bug(spec: dict, create: bool = True) -> Bug:
    """Bug record for one spec entry."""
    project = materialize(spec) if create else buggy_dir(spec)
    rel = spec["buggy_file"]
    return Bug(
        bug_id=spec["bug_id"], dataset="planted", project_dir=project, buggy_file=rel,
        buggy_src=(project / rel).read_text(encoding="utf-8"),
        fixed_src=(repo_dir(spec) / rel).read_text(encoding="utf-8"),
        test_cmd=list(spec["test_cmd"]), description=spec["description"],
        buggy_function=spec.get("buggy_function"),
        meta={k: spec.get(k) for k in ("project", "repo_url", "commit", "bug_type")},
    )


def load(verified_only: bool = True) -> list[Bug]:
    """Planted bugs listed in data/planted_verified.txt (all when verified_only=False)."""
    bugs = [to_bug(s) for s in read_specs()]
    return filter_verified(bugs, "planted") if verified_only else bugs
