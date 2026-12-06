"""JSONL logs: one file per configuration run, one line per bug (spec 11.11)."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, config


def log_path(config_name: str) -> Path:
    """results/logs/{config_name}.jsonl"""
    return config.RESULTS_DIR / "logs" / f"{config_name}.jsonl"


def git_commit() -> str:
    """Current git commit of the Nivaran repository, or 'unknown'."""
    try:
        r = subprocess.run(["git", "-C", str(config.ROOT), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


class JSONLWriter:
    """Appends one JSON line per bug and flushes immediately."""

    def __init__(self, path: Path, cfg: dict, model: str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg, self.model, self.commit = dict(cfg), model, git_commit()

    def write(self, record: dict) -> None:
        """Add config, model, version, commit and timestamp, then append the line."""
        line = {**record, "config": self.cfg, "model": self.model,
                "nivaran_version": __version__, "git_commit": self.commit,
                "timestamp": datetime.now(timezone.utc).isoformat()}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            f.flush()


def read_log(path: Path) -> list[dict]:
    """All records of a log (a truncated last line from a crash is skipped)."""
    path = Path(path)
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            continue
    return out


def done_bug_ids(path: Path) -> set[str]:
    """Bug ids already present in a log (for resume)."""
    return {r["bug_id"] for r in read_log(path) if "bug_id" in r}


def read_all_logs(log_dir: Path | None = None) -> dict[str, list[dict]]:
    """{config_name: records} for every log in results/logs."""
    log_dir = Path(log_dir or config.RESULTS_DIR / "logs")
    return {p.stem: read_log(p) for p in sorted(log_dir.glob("*.jsonl"))}
