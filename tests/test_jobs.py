"""Background job queue: ordering, persistence, failures, interrupted jobs."""

import json
import threading

from nivaran.jobs import CANCELLED, DONE, FAILED, INTERRUPTED, QUEUED, JobQueue
from nivaran.types import RepairResult


def test_job_runs_and_persists(tmp_path):
    q = JobQueue(tmp_path)

    def work(emit):
        emit("reproduced", {"note": "1 failed"})
        r = RepairResult("quixbugs/gcd", "app_hybrid")
        r.status = "pass"
        return r

    job = q.wait(q.submit("gcd", {"mode": "pipeline"}, work).id)
    assert job.status == DONE and job.result["status"] == "pass"
    assert job.events[0]["event"] == "reproduced" and job.events[0]["note"] == "1 failed"
    saved = json.loads((tmp_path / f"{job.id}.json").read_text(encoding="utf-8"))
    assert saved["status"] == DONE
    assert [j.id for j in JobQueue(tmp_path).list()] == [job.id]  # reloaded from disk


def test_failure_is_recorded(tmp_path):
    q = JobQueue(tmp_path)
    job = q.wait(q.submit("boom", {}, lambda emit: 1 / 0).id)
    assert job.status == FAILED and job.error.startswith("ZeroDivisionError")
    assert job.events[-1]["event"] == "traceback"


def test_one_worker_runs_jobs_in_order(tmp_path):
    q = JobQueue(tmp_path, workers=1)
    gate = threading.Event()
    first = q.submit("first", {}, lambda emit: gate.wait(5) and {"status": "pass"})
    second = q.submit("second", {}, lambda emit: {"status": "pass"})
    assert q.get(second.id).status == QUEUED and q.position(second.id) == 1
    gate.set()
    assert q.wait(second.id).status == DONE and q.get(first.id).status == DONE
    assert [j.title for j in q.list()] == ["second", "first"]


def test_unfinished_jobs_become_interrupted(tmp_path):
    (tmp_path / "x.json").write_text(json.dumps(
        {"id": "x", "title": "t", "settings": {}, "status": "running", "created": 1.0}),
        encoding="utf-8")
    job = JobQueue(tmp_path).get("x")
    assert job.status == INTERRUPTED and job.error


def test_delete_only_finished(tmp_path):
    q = JobQueue(tmp_path)
    job = q.wait(q.submit("a", {}, lambda emit: {"status": "pass"}).id)
    assert q.delete(job.id) and q.get(job.id) is None
    assert not (tmp_path / f"{job.id}.json").exists()


def test_live_events_and_result_object_kept_in_memory(tmp_path):
    q = JobQueue(tmp_path)
    marker = object()

    def work(emit):
        emit("custom", {"obj": marker})
        r = RepairResult("b", "c")
        r.status = "fail"
        return r

    job = q.wait(q.submit("t", {}, work).id)
    assert q.live_events(job.id) == [("custom", {"obj": marker})]
    assert q.result_object(job.id).status == "fail"
    assert JobQueue(tmp_path).live_events(job.id) == []  # not persisted


def test_cancel_queued_job_never_runs(tmp_path):
    q = JobQueue(tmp_path, workers=1)
    gate, ran = threading.Event(), []
    first = q.submit("first", {}, lambda emit: gate.wait(5) and {"status": "pass"})
    second = q.submit("second", {}, lambda emit: ran.append(1))
    assert q.cancel(second.id) and q.get(second.id).status == CANCELLED
    gate.set()
    q.wait(first.id)
    q.wait(second.id)
    assert ran == [] and q.get(second.id).status == CANCELLED
    assert not q.cancel(first.id)  # already finished


def test_cancel_running_job_stops_at_next_event(tmp_path):
    q = JobQueue(tmp_path)
    started, go_on, after = threading.Event(), threading.Event(), []

    def work(emit):
        emit("step", {})
        started.set()
        go_on.wait(5)
        emit("step", {})          # raises once cancelled
        after.append(1)

    job = q.submit("long", {}, work)
    started.wait(5)
    assert q.cancel(job.id) and q.cancel_requested(job.id)
    go_on.set()
    done = q.wait(job.id)
    assert done.status == CANCELLED and after == []
    assert json.loads((tmp_path / f"{job.id}.json").read_text(encoding="utf-8"))[
        "status"] == CANCELLED
