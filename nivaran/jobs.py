"""Background job queue for the web app: repairs run outside the page, results persist.

One worker thread by default (the local model can only serve one repair at a time). Every
job is stored as results/app_runs/<id>.json: its settings, status, progress events and
the final RepairResult, so the history survives page reloads and app restarts. Jobs that
were queued or running when the process died are marked "interrupted" on start-up.

While the process lives, the full event objects and the RepairResult object are also kept
in memory (``live_events`` / ``result_object``) so the page can render them richly.
"""

from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import config

QUEUED, RUNNING, DONE, FAILED, INTERRUPTED = "queued", "running", "done", "failed", "interrupted"
CANCELLED = "cancelled"
MAX_EVENTS = 200

Work = Callable[[Callable[[str, dict], None]], Any]   # work(emit) -> RepairResult


class JobCancelled(Exception):
    """Raised inside a job's emit() once the job was cancelled."""


@dataclass
class Job:
    id: str
    title: str
    settings: dict
    status: str = QUEUED
    created: float = field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    events: list[dict] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None

    @property
    def active(self) -> bool:
        return self.status in (QUEUED, RUNNING)

    def to_dict(self) -> dict:
        return asdict(self)


def _summary(event: str, data: dict) -> dict:
    """A small JSON-safe record of a progress event."""
    out: dict[str, Any] = {"event": event, "t": round(time.time(), 2)}
    for k, v in data.items():
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v
        elif hasattr(v, "to_dict"):
            d = v.to_dict()
            out[k] = {kk: d[kk] for kk in ("status", "index", "tool", "target", "method")
                      if kk in d}
    return out


class JobQueue:
    """Thread-safe queue of repair jobs persisted as JSON files."""

    def __init__(self, store: Path | None = None, workers: int = 1) -> None:
        self.store = Path(store or config.RESULTS_DIR / "app_runs")
        self.store.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="nivaran-job")
        self._jobs: dict[str, Job] = {}
        self._live: dict[str, list[tuple[str, dict]]] = {}
        self._objects: dict[str, Any] = {}
        self._cancel: dict[str, threading.Event] = {}
        self._load()

    # ------------------------------------------------------------- persistence
    def _path(self, job_id: str) -> Path:
        return self.store / f"{job_id}.json"

    def _save(self, job: Job) -> None:
        tmp = self._path(job.id).with_suffix(".tmp")
        tmp.write_text(json.dumps(job.to_dict(), default=str), encoding="utf-8")
        tmp.replace(self._path(job.id))

    def _load(self) -> None:
        for p in self.store.glob("*.json"):
            try:
                job = Job(**json.loads(p.read_text(encoding="utf-8")))
            except (OSError, TypeError, json.JSONDecodeError):
                continue
            if job.active:  # the process that ran it is gone
                job.status, job.error = INTERRUPTED, "the app stopped before the job finished"
                job.finished = job.finished or time.time()
                self._save(job)
            self._jobs[job.id] = job

    # ------------------------------------------------------------- API
    def submit(self, title: str, settings: dict, work: Work) -> Job:
        """Queue work(emit); returns the job immediately."""
        job = Job(id=time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6], title=title,
                  settings=dict(settings))
        with self._lock:
            self._jobs[job.id] = job
            self._live[job.id] = []
            self._cancel[job.id] = threading.Event()
            self._save(job)
        self._pool.submit(self._run, job, work)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, limit: int = 100) -> list[Job]:
        """Newest first."""
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)
        return jobs[:limit]

    def position(self, job_id: str) -> int:
        """0 = running or done; n = n jobs ahead of it in the queue."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.status != QUEUED:
                return 0
            return sum(1 for j in self._jobs.values()
                       if j.active and j.created < job.created)

    def cancel(self, job_id: str) -> bool:
        """Ask a queued or running job to stop.

        A queued job never starts. A running job stops at its next progress event (after
        the current model call or test run), since a Python thread cannot be killed safely.
        Returns False when the job is unknown or already finished.
        """
        with self._lock:
            job = self._jobs.get(job_id)
            ev = self._cancel.get(job_id)
            if job is None or ev is None or not job.active:
                return False
            ev.set()
            if job.status == QUEUED:
                job.status, job.error = CANCELLED, "cancelled before it started"
                job.finished = time.time()
                self._save(job)
            return True

    def cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            ev = self._cancel.get(job_id)
            return bool(ev and ev.is_set())

    def live_events(self, job_id: str) -> list[tuple[str, dict]]:
        """The raw (event, data) pairs of a job run by this process (empty otherwise)."""
        with self._lock:
            return list(self._live.get(job_id, ()))

    def result_object(self, job_id: str) -> Any:
        """The object work() returned, if the job ran in this process."""
        with self._lock:
            return self._objects.get(job_id)

    def delete(self, job_id: str) -> bool:
        """Remove a finished job from the history."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.active:
                return False
            del self._jobs[job_id]
            self._live.pop(job_id, None)
            self._objects.pop(job_id, None)
            self._path(job_id).unlink(missing_ok=True)
            return True

    def wait(self, job_id: str, timeout: float = 60.0) -> Job | None:
        """Block until the job is no longer active (for scripts and tests)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            job = self.get(job_id)
            if job is None or not job.active:
                return job
            time.sleep(0.05)
        return self.get(job_id)

    # ------------------------------------------------------------- worker
    def _run(self, job: Job, work: Work) -> None:
        cancel = self._cancel.get(job.id) or threading.Event()
        with self._lock:
            if job.status == CANCELLED:
                return
            job.status, job.started = RUNNING, time.time()
            self._save(job)

        def emit(event: str, data: dict) -> None:
            if cancel.is_set():
                raise JobCancelled
            with self._lock:
                self._live.setdefault(job.id, []).append((event, data))
                if len(job.events) < MAX_EVENTS:
                    job.events.append(_summary(event, data))
                self._save(job)

        try:
            res = work(emit)
            with self._lock:
                job.result = res.to_dict() if hasattr(res, "to_dict") else res
                self._objects[job.id] = res
                job.status = DONE
        except JobCancelled:
            with self._lock:
                job.status, job.error = CANCELLED, "cancelled while running"
        except Exception as e:
            with self._lock:
                job.status = FAILED
                job.error = f"{type(e).__name__}: {e}"
                job.events.append({"event": "traceback",
                                   "text": traceback.format_exc()[-4000:]})
        finally:
            with self._lock:
                job.finished = time.time()
                self._save(job)
