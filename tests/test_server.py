"""Web API (nivaran/server.py): routes, validation, streaming, accounts, static site."""

import json
import threading
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from nivaran import server
from nivaran.accounts import Accounts, check_password
from nivaran.jobs import JobQueue
from nivaran.runner import TestResult
from nivaran.types import Attempt, RepairResult


class FakeBug:
    def __init__(self, bug_id="quixbugs/gcd"):
        self.bug_id = bug_id
        self.dataset = bug_id.split("/")[0]
        self.buggy_file = "gcd.py"
        self.buggy_function = "gcd"
        self.description = "gcd returns the wrong value"
        self.test_cmd = ["test_gcd.py"]
        self.buggy_src = "def gcd(a, b):\n    return a\n"


class FakeServices(server.Services):
    def __init__(self, queue, llm_ok=True, gate=None):
        super().__init__(queue)
        self.llm_ok = llm_ok
        self.gate = gate
        self.uploads = []

    def local_llm_status(self):
        return (True, "ok") if self.llm_ok else (False, "Ollama is not running")

    def docker(self):
        return False

    def make_llm(self, model):
        return object()

    def bugs(self):
        return (FakeBug(), FakeBug("planted/sum"))

    def run(self, bug, cfg, llm, emit):
        failure = TestResult("fail", 0, 1, 0, 0, 0.1, "assert 1 == 2", "")
        emit("reproduced", {"failure": failure})
        if self.gate:
            self.gate.wait(5)
        emit("attempt", {"attempt": Attempt(0, "prompt " * 5000, None, "gcd.py::gcd",
                                            "-x\n+y\n")})
        r = RepairResult(bug.bug_id, cfg["name"], status="pass", final_diff="-x\n+y\n")
        return r

    def prepare_upload(self, data, description, test_cmd):
        from nivaran.datasets.upload import UploadError
        if not description:
            raise UploadError("A bug description is required.")
        self.uploads.append((data, test_cmd))
        return FakeBug("upload/project")


@pytest.fixture(autouse=True)
def _accounts_db(tmp_path, monkeypatch):
    # Never touch the real accounts database from tests.
    monkeypatch.setenv("NIVARAN_ACCOUNTS_DB", str(tmp_path / "accounts.sqlite3"))


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    """A client for the API, logged in as a test user unless logged_in=False."""
    monkeypatch.delenv("NIVARAN_APP_PASSWORD", raising=False)

    def make(logged_in=True, **kw):
        services = FakeServices(JobQueue(tmp_path / "runs"), **kw)
        dist = tmp_path / "dist"
        dist.mkdir(exist_ok=True)
        (dist / "index.html").write_text("<html>site</html>", encoding="utf-8")
        (dist / "app.js").write_text("console.log(1)", encoding="utf-8")
        accounts = Accounts(tmp_path / "accounts.sqlite3")
        client = TestClient(server.create_app(services, dist, poll=0.01, accounts=accounts))
        if logged_in:
            r = client.post("/api/auth/signup", json={
                "name": "Test", "email": f"t{accounts.count()}@example.com",
                "password": "correct horse"})
            client.headers["Authorization"] = f"Bearer {r.json()['token']}"
        return client, services

    return make


def wait_done(client, job_id):
    lines = [json.loads(x) for x in client.get(f"/api/repairs/{job_id}/stream").text.splitlines()
             if x.strip()]
    return lines


def test_status_and_bugs(make_client):
    client, _ = make_client()
    s = client.get("/api/status").json()
    assert s["llm_ok"] is True and s["docker"] is False and "api_key" in s
    assert "NIVARAN" not in json.dumps(s)
    bugs = client.get("/api/bugs").json()
    assert [b["bug_id"] for b in bugs] == ["quixbugs/gcd", "planted/sum"]
    one = client.get("/api/bugs/quixbugs/gcd").json()
    assert one["buggy_src"].startswith("def gcd") and one["test_cmd"] == ["test_gcd.py"]
    assert client.get("/api/bugs/nope/x").status_code == 404


def test_repair_runs_and_streams(make_client):
    client, _ = make_client()
    r = client.post("/api/repairs", json={"bug_id": "quixbugs/gcd", "mode": "Pipeline",
                                          "retriever": "hybrid", "rounds": 1})
    assert r.status_code == 201
    job_id = r.json()["id"]
    lines = wait_done(client, job_id)
    kinds = [x["event"] for x in lines if x["event"] != "heartbeat"]
    assert kinds == ["reproduced", "attempt", "end"]
    assert lines[0]["failure"]["first_failure"] == "assert 1 == 2"
    attempt = next(x for x in lines if x["event"] == "attempt")["attempt"]
    assert len(attempt["prompt"]) < 13000 and "more characters" in attempt["prompt"]
    end = lines[-1]["job"]
    assert end["status"] == "done" and end["result"]["status"] == "pass"
    full = client.get(f"/api/repairs/{job_id}").json()
    assert full["outcome"] == "pass" and [e["event"] for e in full["live"]] == [
        "reproduced", "attempt"]
    assert client.get("/api/repairs").json()[0]["id"] == job_id
    assert client.delete(f"/api/repairs/{job_id}").status_code == 204
    assert client.get(f"/api/repairs/{job_id}").status_code == 404


@pytest.mark.parametrize("body,msg", [
    ({"bug_id": "quixbugs/gcd", "mode": "Fast"}, "mode"),
    ({"bug_id": "quixbugs/gcd", "model": "GPT"}, "model"),
    ({"bug_id": "quixbugs/gcd", "retriever": "magic"}, "retriever"),
    ({"bug_id": "quixbugs/gcd", "rounds": 7}, "rounds"),
    ({"bug_id": "quixbugs/gcd", "rounds": "x"}, "rounds"),
])
def test_bad_settings(make_client, body, msg):
    client, _ = make_client()
    r = client.post("/api/repairs", json=body)
    assert r.status_code == 400 and msg in r.json()["error"]


def test_bad_requests(make_client, monkeypatch):
    client, _ = make_client()
    assert client.post("/api/repairs", content=b"not json").status_code == 400
    assert client.post("/api/repairs", json=[1]).status_code == 400
    assert client.post("/api/repairs", json={"bug_id": "x/y"}).status_code == 404
    monkeypatch.delenv("NIVARAN_API_KEY", raising=False)
    r = client.post("/api/repairs", json={"bug_id": "quixbugs/gcd", "model": "API"})
    assert r.status_code == 409 and "NIVARAN_API_KEY" in r.json()["error"]
    assert client.get("/api/repairs/missing").status_code == 404
    assert client.get("/api/unknown").status_code == 404


def test_local_model_missing(make_client):
    client, _ = make_client(llm_ok=False)
    r = client.post("/api/repairs", json={"bug_id": "quixbugs/gcd"})
    assert r.status_code == 409 and "Ollama" in r.json()["error"]


def test_cancel_running_job(make_client):
    gate = threading.Event()
    client, services = make_client(gate=gate)
    job_id = client.post("/api/repairs", json={"bug_id": "quixbugs/gcd",
                                               "mode": "Agent"}).json()["id"]
    assert client.delete(f"/api/repairs/{job_id}").status_code == 409  # still running
    r = client.post(f"/api/repairs/{job_id}/cancel")
    assert r.status_code == 200 and r.json()["cancel_requested"] is True
    gate.set()
    job = services.queue.wait(job_id, 5)
    assert job.status == "cancelled"
    assert client.post(f"/api/repairs/{job_id}/cancel").status_code == 409


def test_upload(make_client):
    client, services = make_client()
    r = client.post("/api/repairs/upload?description=crash&test_cmd=pytest%20tests",
                    content=b"PK zip bytes")
    assert r.status_code == 201 and services.uploads == [(b"PK zip bytes", "pytest tests")]
    r = client.post("/api/repairs/upload", content=b"zip")
    assert r.status_code == 400 and "description" in r.json()["error"]


def test_upload_too_large(make_client, monkeypatch):
    import nivaran.datasets.upload as up
    monkeypatch.setattr(up, "MAX_BYTES", 10)
    client, _ = make_client()
    r = client.post("/api/repairs/upload?description=x", content=b"x" * 20)
    assert r.status_code == 413


def test_results(make_client, tmp_path, monkeypatch):
    client, _ = make_client()
    monkeypatch.setattr(server.config, "RESULTS_DIR", tmp_path / "res")
    assert client.get("/api/results").json()["metrics"] == []
    (tmp_path / "res" / "metrics").mkdir(parents=True)
    (tmp_path / "res" / "metrics" / "metrics.csv").write_text(
        "config,plausible_rate\nb3,0.5\n", encoding="utf-8")
    assert client.get("/api/results").json()["metrics"] == [
        {"config": "b3", "plausible_rate": "0.5"}]


def test_api_needs_log_in(make_client):
    client, _ = make_client(logged_in=False)
    assert client.get("/api/bugs").status_code == 401
    assert client.get("/api/bugs", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/").status_code == 200  # the site itself is public
    assert client.get("/api/results").status_code == 200  # numbers on the landing page
    assert client.get("/api/auth").json() == {"user": None, "signup_code": False}


def test_sign_up_log_in_log_out(make_client, monkeypatch):
    monkeypatch.setattr(server, "FREE_ATTEMPTS", 100)
    client, _ = make_client(logged_in=False)
    r = client.post("/api/auth/signup", json={"name": "Asha", "email": "Asha@Example.com",
                                              "password": "long enough"})
    assert r.status_code == 201
    assert r.json()["user"] == {"name": "Asha", "email": "asha@example.com"}
    again = client.post("/api/auth/signup", json={"name": "A", "email": "asha@example.com",
                                                  "password": "long enough"})
    assert again.status_code == 400 and "already exists" in again.json()["error"]

    bad = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "nope"})
    assert bad.status_code == 401 and bad.json()["error"] == "Wrong email or password."
    unknown = client.post("/api/auth/login", json={"email": "x@example.com", "password": "x"})
    assert unknown.json()["error"] == "Wrong email or password."  # same message either way

    r = client.post("/api/auth/login",
                    json={"email": "ASHA@example.com", "password": "long enough"})
    token = r.json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/bugs", headers=auth).status_code == 200
    assert client.get("/api/auth", headers=auth).json()["user"]["name"] == "Asha"
    client.post("/api/auth/logout", headers=auth)
    assert client.get("/api/bugs", headers=auth).status_code == 401


def test_sign_up_rules(make_client):
    client, _ = make_client(logged_in=False)
    for body, msg in [
        ({"name": "", "email": "a@b.co", "password": "long enough"}, "name"),
        ({"name": "A", "email": "not-an-email", "password": "long enough"}, "email"),
        ({"name": "A", "email": "a@b.co", "password": "short"}, "8 characters"),
    ]:
        r = client.post("/api/auth/signup", json=body)
        assert r.status_code == 400 and msg in r.json()["error"]
    assert client.post("/api/auth/signup", content=b"not json").status_code == 400


def test_sign_up_needs_access_code_when_password_set(make_client, monkeypatch):
    client, _ = make_client(logged_in=False)
    monkeypatch.setenv("NIVARAN_APP_PASSWORD", "s3cret")
    monkeypatch.setattr(server, "FREE_ATTEMPTS", 100)
    assert client.get("/api/auth").json()["signup_code"] is True
    body = {"name": "A", "email": "a@b.co", "password": "long enough"}
    assert client.post("/api/auth/signup", json=body).status_code == 403
    assert client.post("/api/auth/signup", json={**body, "code": "nope"}).status_code == 403
    assert client.post("/api/auth/signup", json={**body, "code": "s3cret"}).status_code == 201


def test_accounts_store_only_hashes(tmp_path):
    store = Accounts(tmp_path / "a.sqlite3")
    store.sign_up("A", "a@b.co", "long enough")
    token = store.log_in("a@b.co", "long enough")
    raw = (tmp_path / "a.sqlite3").read_bytes()
    assert b"long enough" not in raw and token.encode() not in raw
    assert store.user_for(token).email == "a@b.co"
    assert store.user_for("") is None and store.user_for("x") is None
    assert not check_password("x", "garbage") and not check_password("x", "md5$aa$bb")


def test_static_site(make_client):
    client, _ = make_client()
    assert client.get("/").text == "<html>site</html>"
    assert client.get("/app/history").text == "<html>site</html>"  # client-side route
    assert client.get("/app.js").text == "console.log(1)"
    assert client.get("/../pyproject.toml").text == "<html>site</html>"


def test_site_is_gzipped_but_the_stream_is_not(make_client):
    client, _ = make_client()
    big = "body { color: #111 }\n" * 200
    (client.app.state.dist / "big.css").write_bytes(big.encode())
    r = client.get("/big.css", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and r.text == big
    job_id = client.post("/api/repairs", json={"bug_id": "quixbugs/gcd", "mode": "Pipeline",
                                               "retriever": "hybrid", "rounds": 1}).json()["id"]
    s = client.get(f"/api/repairs/{job_id}/stream", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in s.headers and s.text.strip()


def test_site_not_built(tmp_path):
    app = server.create_app(FakeServices(JobQueue(tmp_path / "q")), tmp_path / "none",
                            accounts=Accounts(":memory:"))
    r = TestClient(app).get("/")
    assert r.status_code == 404 and "npm run build" in r.json()["error"]


def test_check_host(monkeypatch):
    monkeypatch.delenv("NIVARAN_APP_PASSWORD", raising=False)
    server.check_host("127.0.0.1")
    with pytest.raises(SystemExit):
        server.check_host("0.0.0.0")
    monkeypatch.setenv("NIVARAN_APP_PASSWORD", "x")
    server.check_host("0.0.0.0")


def test_to_json_handles_objects():
    out = server.to_json({"p": Path("a/b"), "t": (1, 2), "o": object(), 3: None})
    assert out["p"] == str(Path("a/b")) and out["t"] == [1, 2] and out["3"] is None
    assert out["o"].startswith("<object")
