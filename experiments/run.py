"""Run one configuration over its dataset, one JSONL line per bug, resumable (spec 11.12).

    python -m experiments.run --config experiments/configs/quixbugs_b4-3_local.yaml
    python -m experiments.run --config X.yaml --bugs quixbugs/gcd,quixbugs/sqrt --fresh
    python -m experiments.run --all
"""

from __future__ import annotations

import argparse
import sys
import time
import traceback
from pathlib import Path

import yaml

from nivaran import config
from nivaran.datasets import Bug, load_dataset
from nivaran.indexing.cache import get_or_build_index
from nivaran.llm.base import LLM
from nivaran.logging import JSONLWriter, done_bug_ids, log_path
from nivaran.pipeline import EventFn, repair, repair_sampled
from nivaran.retrieval import get_retriever
from nivaran.types import RepairResult

CONFIG_DIR = Path(__file__).resolve().parent / "configs"
MODES = ("pipeline", "sampled", "agent", "agent_plus")
DEFAULTS = {"retriever": "hybrid", "mode": "pipeline", "feedback_rounds": 0, "samples": 1,
            "model": "local", "top_k": 5, "bugs": "all"}


def load_config(path: Path) -> dict:
    """Read and validate a configuration YAML."""
    cfg = {**DEFAULTS, **(yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {})}
    for key in ("name", "dataset"):
        if key not in cfg:
            raise ValueError(f"{path}: missing '{key}'")
    if cfg["mode"] not in MODES:
        raise ValueError(f"{path}: mode must be one of {MODES}")
    return cfg


def run_one(bug: Bug, cfg: dict, llm: LLM, on_event: EventFn | None = None) -> RepairResult:
    """Repair one bug with one configuration (also used by the web app)."""
    mode, name = cfg["mode"], cfg["name"]
    if mode in ("agent", "agent_plus"):
        from nivaran.agent.debug_agent import run_agent
        return run_agent(bug, llm, agent_plus=(mode == "agent_plus"), config_name=name,
                         on_event=on_event, use_vectors=cfg.get("use_vectors", True))
    retriever = get_retriever(cfg["retriever"], cfg.get("top_k"))
    if cfg.get("use_vectors") is False and hasattr(retriever, "use_vectors"):
        retriever.use_vectors = False
    if mode == "sampled":
        return repair_sampled(bug, retriever, llm, int(cfg["samples"]), name, on_event)
    return repair(bug, retriever, llm, int(cfg["feedback_rounds"]), config_name=name,
                  on_event=on_event)


def bug_fields(bug: Bug) -> dict:
    """Ground-truth fields added to every log line (for metrics)."""
    rng = None
    if bug.buggy_function and bug.buggy_file:
        try:
            idx = get_or_build_index(bug.project_dir)
            hits = [c for c in idx.chunks if c.file == bug.buggy_file
                    and c.qualname == bug.buggy_function]
            rng = [hits[0].start_line, hits[0].end_line] if hits else None
        except Exception:
            rng = None
    return {"dataset": bug.dataset, "buggy_file": bug.buggy_file,
            "buggy_function": bug.buggy_function, "buggy_range": rng}


def select_bugs(cfg: dict, only: list[str] | None, bugs: list[Bug] | None) -> list[Bug]:
    """The configuration's bugs, optionally restricted to `only`."""
    all_bugs = bugs if bugs is not None else load_dataset(cfg["dataset"])
    wanted = cfg.get("bugs", "all")
    if wanted != "all":
        all_bugs = [b for b in all_bugs if b.bug_id in set(wanted)]
    if only:
        all_bugs = [b for b in all_bugs if b.bug_id in set(only)]
    return all_bugs


def run_config(cfg: dict, only: list[str] | None = None, fresh: bool = False,
               llm: LLM | None = None, bugs: list[Bug] | None = None,
               out=print) -> Path:
    """Run every not-yet-logged bug of a configuration; returns the log path."""
    path = log_path(cfg["name"])
    if fresh and path.exists():
        path.unlink()
    if cfg.get("mode") in ("agent", "agent_plus") and llm is None:
        # run_snippet only works in the Docker sandbox; without it agent runs would not be
        # comparable across machines, so agent configurations need Docker.
        from nivaran import sandbox
        if not sandbox.available():
            out(f"SKIP {cfg['name']}: agent configurations need the Docker sandbox "
                "(start Docker Desktop).")
            return path
        sandbox.ensure_sandbox_image()
    if llm is None:
        from nivaran.llm.api_client import MissingAPIKey, get_llm
        try:
            llm = get_llm(cfg["model"])
        except MissingAPIKey as e:
            out(f"SKIP {cfg['name']}: {e}")
            return path
    try:
        todo = select_bugs(cfg, only, bugs)
    except FileNotFoundError as e:
        out(f"SKIP {cfg['name']}: {e}")
        return path
    if not todo:
        out(f"SKIP {cfg['name']}: no verified bugs for dataset {cfg['dataset']!r}")
        return path
    done = done_bug_ids(path)
    writer = JSONLWriter(path, cfg, getattr(llm, "model", "unknown"))
    out(f"== {cfg['name']}: {len(todo)} bugs, {len(done & {b.bug_id for b in todo})} done")
    for bug in todo:
        if bug.bug_id in done:
            continue
        start = time.monotonic()
        try:
            res = run_one(bug, cfg, llm).to_dict()
        except Exception:
            res = RepairResult(bug.bug_id, cfg["name"], status="error",
                               error=traceback.format_exc(),
                               seconds=time.monotonic() - start).to_dict()
        writer.write({**res, **bug_fields(bug)})
        n = len(res["agent_steps"]) or len(res["attempts"])
        unit = "steps" if res["agent_steps"] else "attempts"
        out(f"{bug.bug_id:40s} {res['status']:8s} {n:2d} {unit:8s} {res['seconds']:7.1f}s")
    return path


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Run Nivaran experiment configurations.")
    ap.add_argument("--config", type=Path)
    ap.add_argument("--all", action="store_true", help="run every YAML in configs/")
    ap.add_argument("--bugs", help="comma-separated bug ids to run")
    ap.add_argument("--fresh", action="store_true", help="delete the old log first")
    args = ap.parse_args(argv)
    paths = sorted(CONFIG_DIR.glob("*.yaml")) if args.all else [args.config]
    if not paths or paths == [None]:
        ap.error("give --config <yaml> or --all")
    only = args.bugs.split(",") if args.bugs else None
    for p in paths:
        run_config(load_config(p), only, args.fresh)
    print(f"Logs in {config.RESULTS_DIR / 'logs'}")


if __name__ == "__main__":
    sys.exit(main())
