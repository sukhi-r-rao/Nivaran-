"""HTTP API for the web front end (web/), on top of the same job queue as the Streamlit app.

    python -m nivaran.server                 # http://127.0.0.1:8765  (API + built site)
    python -m nivaran.server --port 9000

Accounts: every /api call except /api/auth/* and /api/results needs
"Authorization: Bearer <session token>".
A token comes from signing up or logging in (nivaran/accounts.py: SQLite, scrypt hashes,
14-day sessions). Failed log-ins get a growing delay.
- Without NIVARAN_APP_PASSWORD the server only binds to localhost; it refuses any other
  address. With it, signing up also needs that password as an access code, so strangers
  who can reach the server cannot create accounts.
- Uploaded projects are untrusted: their tests run only in the Docker sandbox.
- The API key is read only from NIVARAN_API_KEY and never returned or logged.

Starlette and uvicorn ship with Streamlit (the ``app`` extra), so this adds no new packages.
Progress is streamed as newline-delimited JSON (one event per line), which a browser reads
with fetch(), so the session header also works for the stream.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import json
import os
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from . import config
from .accounts import AccountError, Accounts
from .jobs import JobQueue

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
WEB_DIST = config.ROOT / "web" / "dist"
ACCOUNTS_DB = config.ROOT / ".nivaran_data" / "accounts.sqlite3"
MODES = {"Pipeline", "Agent"}
MODELS = {"Local", "API"}
RETRIEVERS = {"hybrid", "plain_rag", "whole_file", "none"}
ROUNDS = {0, 1, 3}
TEXT_LIMIT = 12000          # long prompts and outputs are cut in API replies
FREE_ATTEMPTS = 3


# ----------------------------------------------------------------------------- helpers

def _cut(text: Any, limit: int = TEXT_LIMIT) -> Any:
    if isinstance(text, str) and len(text) > limit:
        return text[:limit] + f"\n… ({len(text) - limit} more characters)"
    return text


def to_json(value: Any) -> Any:
    """Event payloads hold dataclasses (Attempt, AgentStep, TestResult, …): make them JSON."""
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    if isinstance(value, dict):
        return {str(k): to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return _cut(value)
    return str(value)


def job_json(job, queue: JobQueue, full: bool = False) -> dict:
    d = {"id": job.id, "title": job.title, "settings": job.settings, "status": job.status,
         "created": job.created, "started": job.started, "finished": job.finished,
         "error": job.error, "position": queue.position(job.id),
         "cancel_requested": queue.cancel_requested(job.id),
         "outcome": (job.result or {}).get("status")}
    if full:
        d["result"] = to_json(job.result) if job.result else None
        d["events"] = job.events
    return d


class Settings:
    """Validated repair settings from a request."""

    def __init__(self, data: dict) -> None:
        self.mode = data.get("mode", "Pipeline")
        self.model = data.get("model", "Local")
        self.retriever = data.get("retriever", "hybrid")
        try:
            self.rounds = int(data.get("rounds", 3))
        except (TypeError, ValueError):
            self.rounds = -1
        if self.mode not in MODES:
            raise HTTPException(400, f"mode must be one of {sorted(MODES)}")
        if self.model not in MODELS:
            raise HTTPException(400, f"model must be one of {sorted(MODELS)}")
        if self.retriever not in RETRIEVERS:
            raise HTTPException(400, f"retriever must be one of {sorted(RETRIEVERS)}")
        if self.rounds not in ROUNDS:
            raise HTTPException(400, "rounds must be 0, 1 or 3")


# ----------------------------------------------------------------------------- services
# Small seams so tests can replace the model and the datasets.

class Services:
    def __init__(self, queue: JobQueue | None = None) -> None:
        self.queue = queue or JobQueue()

    @staticmethod
    def local_llm_status() -> tuple[bool, str]:
        from .llm.ollama_client import OllamaClient
        return OllamaClient().available()

    @staticmethod
    def docker() -> bool:
        from . import sandbox
        return sandbox.available(refresh=True)

    @staticmethod
    def make_llm(model: str):
        from .llm.api_client import get_llm
        return get_llm("api" if model == "API" else "local")

    @staticmethod
    @lru_cache(maxsize=1)
    def bugs() -> tuple:
        from .datasets import load_dataset
        out = []
        for name in ("quixbugs", "planted", "bugsinpy"):
            try:
                out += list(load_dataset(name))
            except Exception:
                continue
        return tuple(out)

    def get_bug(self, bug_id: str):
        for b in self.bugs():
            if b.bug_id == bug_id:
                return b
        return None

    @staticmethod
    def run(bug, cfg: dict, llm, emit):
        from experiments.run import run_one
        return run_one(bug, cfg, llm, emit)

    @staticmethod
    def prepare_upload(data: bytes, description: str, test_cmd: str):
        from .datasets.upload import bug_from_upload, sandbox_upload
        bug = bug_from_upload(data, description, test_cmd)
        sandbox_upload(bug)
        return bug


# ----------------------------------------------------------------------------- routes

def svc(request: Request) -> Services:
    return request.app.state.services


async def status(request: Request) -> JSONResponse:
    s = svc(request)
    ok, msg = await run_in_threadpool(s.local_llm_status)
    docker = await run_in_threadpool(s.docker)
    return JSONResponse({"llm_ok": ok, "llm_msg": msg, "local_model": config.LOCAL_MODEL,
                         "api_model": config.API_MODEL, "api_key": bool(config.api_key()),
                         "docker": docker, "embed_model": config.EMBED_MODEL})


def _bug_summary(b) -> dict:
    return {"bug_id": b.bug_id, "dataset": b.dataset, "buggy_file": b.buggy_file,
            "buggy_function": b.buggy_function, "description": _cut(b.description, 600)}


async def list_bugs(request: Request) -> JSONResponse:
    bugs = await run_in_threadpool(svc(request).bugs)
    return JSONResponse([_bug_summary(b) for b in bugs])


async def get_bug(request: Request) -> JSONResponse:
    bug = await run_in_threadpool(svc(request).get_bug, request.path_params["bug_id"])
    if bug is None:
        raise HTTPException(404, "unknown bug")
    return JSONResponse({**_bug_summary(bug), "description": bug.description,
                         "test_cmd": list(bug.test_cmd), "buggy_src": _cut(bug.buggy_src)})


def _submit(s: Services, bug, st: Settings) -> dict:
    if st.model == "Local":
        ok, msg = s.local_llm_status()
        if not ok:
            raise HTTPException(409, msg)
    elif not config.api_key():
        raise HTTPException(409, "Set NIVARAN_API_KEY to use the API model.")
    llm = s.make_llm(st.model)
    agent = st.mode == "Agent"
    cfg = {"name": f"app_{'b5plus' if agent else st.retriever}", "dataset": bug.dataset,
           "mode": "agent_plus" if agent else "pipeline",
           "retriever": "hybrid" if agent else st.retriever,
           "feedback_rounds": st.rounds, "samples": 1}
    settings = {"bug_id": bug.bug_id, "mode": st.mode, "model": st.model,
                "retriever": cfg["retriever"], "feedback_rounds": cfg["feedback_rounds"]}
    job = s.queue.submit(bug.bug_id, settings, lambda emit: s.run(bug, cfg, llm, emit))
    return job_json(job, s.queue)


async def create_repair(request: Request) -> JSONResponse:
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "send a JSON body") from None
    if not isinstance(data, dict):
        raise HTTPException(400, "send a JSON object")
    st = Settings(data)
    s = svc(request)
    bug = await run_in_threadpool(s.get_bug, str(data.get("bug_id", "")))
    if bug is None:
        raise HTTPException(404, "unknown bug")
    return JSONResponse(await run_in_threadpool(_submit, s, bug, st), status_code=201)


async def upload_repair(request: Request) -> JSONResponse:
    """Body: the .zip itself. Settings, description and test command in the query string."""
    from .datasets.upload import MAX_BYTES, UploadError
    from .sandbox import SandboxUnavailable
    q = dict(request.query_params)
    st = Settings(q)
    length = int(request.headers.get("content-length") or 0)
    if length > MAX_BYTES:
        raise HTTPException(413, "The archive is larger than 50 MB.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:
            raise HTTPException(413, "The archive is larger than 50 MB.")
    s = svc(request)
    try:
        bug = await run_in_threadpool(s.prepare_upload, bytes(body), q.get("description", ""),
                                      q.get("test_cmd", "pytest"))
    except (UploadError, SandboxUnavailable) as e:
        raise HTTPException(400, str(e)) from None
    except RuntimeError as e:
        raise HTTPException(500, f"Could not prepare the sandbox: {e}") from None
    return JSONResponse(await run_in_threadpool(_submit, s, bug, st), status_code=201)


async def list_repairs(request: Request) -> JSONResponse:
    q = svc(request).queue
    return JSONResponse([job_json(j, q) for j in q.list(limit=500)])


def _job_or_404(request: Request):
    q = svc(request).queue
    job = q.get(request.path_params["job_id"])
    if job is None:
        raise HTTPException(404, "unknown job")
    return q, job


async def get_repair(request: Request) -> JSONResponse:
    q, job = _job_or_404(request)
    d = job_json(job, q, full=True)
    d["live"] = [{"event": e, **to_json(data)} for e, data in q.live_events(job.id)]
    return JSONResponse(d)


async def stream_repair(request: Request) -> StreamingResponse:
    """Newline-delimited JSON: every progress event, then a final {"event": "end", job}."""
    q, job = _job_or_404(request)
    poll = request.app.state.poll

    async def gen():
        sent = 0
        while True:
            events = q.live_events(job.id)
            for e, data in events[sent:]:
                yield json.dumps({"event": e, **to_json(data)}) + "\n"
            sent = len(events)
            current = q.get(job.id)
            if current is None or not current.active:
                yield json.dumps({"event": "end",
                                  "job": job_json(current, q, full=True) if current else None})
                yield "\n"
                return
            yield json.dumps({"event": "heartbeat", "status": current.status,
                              "position": q.position(job.id)}) + "\n"
            if await request.is_disconnected():
                return
            await asyncio.sleep(poll)

    return StreamingResponse(gen(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


async def cancel_repair(request: Request) -> JSONResponse:
    q, job = _job_or_404(request)
    if not q.cancel(job.id):
        raise HTTPException(409, "the job has already finished")
    return JSONResponse(job_json(q.get(job.id), q))


async def delete_repair(request: Request) -> Response:
    q, job = _job_or_404(request)
    if not q.delete(job.id):
        raise HTTPException(409, "a running job cannot be deleted; cancel it first")
    return Response(status_code=204)


async def results(request: Request) -> JSONResponse:
    """Experiment metrics from experiments/report.py (empty lists before the first run)."""
    import csv
    out: dict[str, list] = {}
    for name in ("metrics", "recall", "mcnemar", "failures"):
        p = config.RESULTS_DIR / "metrics" / f"{name}.csv"
        if p.exists():
            with p.open(encoding="utf-8", newline="") as f:
                out[name] = list(csv.DictReader(f))
        else:
            out[name] = []
    return JSONResponse(out)


def _bearer(request: Request) -> str:
    given = request.headers.get("authorization", "")
    return given[7:].strip() if given.lower().startswith("bearer ") else ""


async def _json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except (json.JSONDecodeError, ValueError):
        raise HTTPException(400, "expected a JSON body") from None
    if not isinstance(body, dict):
        raise HTTPException(400, "expected a JSON object")
    return body


async def _slow_down(request: Request) -> None:
    """Count a failed attempt; after a few, wait longer each time (slows down guessing)."""
    state = request.app.state
    with state.fail_lock:
        state.failures += 1
        failures = state.failures
    if failures > FREE_ATTEMPTS:
        await asyncio.sleep(min(2 ** (failures - FREE_ATTEMPTS), 30))


def _same(a: str, b: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(),
                               hashlib.sha256(b.encode()).digest())


async def auth_info(request: Request) -> JSONResponse:
    accounts: Accounts = request.app.state.accounts
    user = await run_in_threadpool(accounts.user_for, _bearer(request))
    return JSONResponse({"user": user.public() if user else None,
                         "signup_code": config.app_password() is not None})


async def sign_up(request: Request) -> JSONResponse:
    body = await _json_body(request)
    code = config.app_password()
    if code is not None and not _same(str(body.get("code") or ""), code):
        await _slow_down(request)
        return JSONResponse({"error": "Wrong access code."}, status_code=403)
    accounts: Accounts = request.app.state.accounts
    password = str(body.get("password") or "")
    try:
        user = await run_in_threadpool(accounts.sign_up, str(body.get("name") or ""),
                                       str(body.get("email") or ""), password)
        token = await run_in_threadpool(accounts.log_in, user.email, password)
    except AccountError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return JSONResponse({"token": token, "user": user.public()}, status_code=201)


async def log_in(request: Request) -> JSONResponse:
    body = await _json_body(request)
    accounts: Accounts = request.app.state.accounts
    email = str(body.get("email") or "")
    try:
        token = await run_in_threadpool(accounts.log_in, email, str(body.get("password") or ""))
    except AccountError as e:
        await _slow_down(request)
        return JSONResponse({"error": str(e)}, status_code=401)
    with request.app.state.fail_lock:
        request.app.state.failures = 0
    user = await run_in_threadpool(accounts.user_for, token)
    return JSONResponse({"token": token, "user": user.public() if user else None})


async def log_out(request: Request) -> JSONResponse:
    await run_in_threadpool(request.app.state.accounts.log_out, _bearer(request))
    return JSONResponse({"ok": True})


async def not_found(request: Request) -> JSONResponse:
    return JSONResponse({"error": "not found"}, status_code=404)


async def site(request: Request) -> Response:
    """The built web front end: the landing page (index.html) and the app (app.html, for /app
    and every path under it, which the app routes on the client)."""
    dist: Path = request.app.state.dist
    rel = request.path_params.get("path", "")
    target = (dist / rel).resolve()
    if rel and target.is_file() and dist.resolve() in target.parents:
        return FileResponse(target)
    app_page = dist / "app.html"
    if (rel == "app" or rel.startswith("app/")) and app_page.exists():
        return FileResponse(app_page)
    index = dist / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"error": "the web front end is not built; run: cd web && npm run "
                                  "build"}, status_code=404)


# ----------------------------------------------------------------------------- auth

# Open without logging in: the auth routes, and the aggregate experiment numbers the public
# landing page shows (no code, no bug details, no run history).
PUBLIC_API = ("/api/auth", "/api/results")


class SessionGate(BaseHTTPMiddleware):
    """Every /api/* call needs a valid session token, except PUBLIC_API and /api/auth/*."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if (not path.startswith("/api/") or path in PUBLIC_API
                or path.startswith("/api/auth/")):
            return await call_next(request)
        accounts: Accounts = request.app.state.accounts
        user = await run_in_threadpool(accounts.user_for, _bearer(request))
        if user is None:
            return JSONResponse({"error": "log in required"}, status_code=401)
        request.state.user = user
        return await call_next(request)


async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


def create_app(services: Services | None = None, dist: Path | None = None,
               poll: float = 0.5, accounts: Accounts | None = None) -> Starlette:
    routes = [
        Route("/api/auth", auth_info),
        Route("/api/auth/signup", sign_up, methods=["POST"]),
        Route("/api/auth/login", log_in, methods=["POST"]),
        Route("/api/auth/logout", log_out, methods=["POST"]),
        Route("/api/status", status),
        Route("/api/bugs", list_bugs),
        Route("/api/bugs/{bug_id:path}", get_bug),
        Route("/api/repairs", list_repairs, methods=["GET"]),
        Route("/api/repairs", create_repair, methods=["POST"]),
        Route("/api/repairs/upload", upload_repair, methods=["POST"]),
        Route("/api/repairs/{job_id}", get_repair, methods=["GET"]),
        Route("/api/repairs/{job_id}", delete_repair, methods=["DELETE"]),
        Route("/api/repairs/{job_id}/stream", stream_repair),
        Route("/api/repairs/{job_id}/cancel", cancel_repair, methods=["POST"]),
        Route("/api/results", results),
        Route("/api/{rest:path}", not_found),
        Route("/{path:path}", site),
    ]
    # gzip for the site's HTML, CSS and JS and the JSON API. The live repair stream (NDJSON) stays
    # uncompressed so each event reaches the browser as it happens, not when a buffer fills.
    no_gzip = (*DEFAULT_EXCLUDED_CONTENT_TYPES, "application/x-ndjson")
    gzip = Middleware(GZipMiddleware, minimum_size=1024, exclude_content_types=no_gzip)
    app = Starlette(routes=routes, middleware=[gzip, Middleware(SessionGate)],
                    exception_handlers={HTTPException: http_error})
    app.state.services = services or Services()
    app.state.dist = Path(dist or WEB_DIST)
    app.state.poll = poll
    app.state.accounts = accounts or Accounts(os.environ.get("NIVARAN_ACCOUNTS_DB") or ACCOUNTS_DB)
    app.state.failures = 0
    app.state.fail_lock = threading.Lock()
    return app


def check_host(host: str) -> None:
    """Refuse to serve on a network address without a password."""
    if host not in LOCAL_HOSTS and config.app_password() is None:
        raise SystemExit("Refusing to serve on a network address without a password. Set "
                         "NIVARAN_APP_PASSWORD, or use --host 127.0.0.1.")


def main(argv: list[str] | None = None) -> None:  # pragma: no cover - starts a server
    ap = argparse.ArgumentParser(description="Nivaran web API and site")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args(argv)
    check_host(args.host)
    import uvicorn
    print(f"Nivaran on http://{args.host}:{args.port}  ({time.strftime('%H:%M:%S')})")
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":  # pragma: no cover
    main()
