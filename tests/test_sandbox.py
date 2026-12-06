"""Sandbox rules that hold without Docker; real container runs are marked slow."""

import pytest

from nivaran import config, sandbox
from nivaran.agent.tools import AgentTools, ToolError


def test_docker_args_are_hardened(tmp_path):
    args = sandbox.docker_run_args("img:1", tmp_path, "c1")
    joined = " ".join(args)
    for flag in ("--network none", "--cap-drop ALL", "--security-opt no-new-privileges",
                 "--read-only", f"--memory {config.SANDBOX_MEMORY}",
                 f"--pids-limit {config.SANDBOX_PIDS}", f"--cpus {config.SANDBOX_CPUS}"):
        assert flag in joined
    assert args[-1] == "img:1" and "--rm" in args


def test_image_for_prefers_bug_image(calc_bug):
    assert sandbox.image_for(calc_bug) == config.SANDBOX_IMAGE
    calc_bug.meta["docker_image"] = "proj:1"
    assert sandbox.image_for(calc_bug) == "proj:1"


def test_run_snippet_refused_without_docker(calc_bug, monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda refresh=False: False)
    tools = AgentTools(calc_bug, None, None)
    with pytest.raises(ToolError, match="Docker sandbox is not running"):
        tools.run_snippet("print(1)")


def test_require_raises_without_docker(monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda refresh=False: False)
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox.require()


@pytest.mark.slow
def test_snippet_runs_in_container_without_network(calc_bug):
    if not sandbox.available():
        pytest.skip("Docker is not running")
    sandbox.ensure_sandbox_image()
    tools = AgentTools(calc_bug, None, None)
    out = tools.run_snippet("from calc.ops import add\nprint(add(2, 3))")
    assert "exit code: 0" in out and "-1" in out
    net = tools.run_snippet("import socket\nsocket.create_connection(('1.1.1.1', 53), 3)")
    assert "exit code: 0" not in net


@pytest.fixture
def docker_work(tmp_path):
    if not sandbox.available():
        pytest.skip("Docker is not running")
    sandbox.ensure_sandbox_image()
    return tmp_path


def run_in_sandbox(work, code: str, timeout_s: int = 20):
    (work / "probe.py").write_text(code, encoding="utf-8")
    return sandbox.run_python(work, "probe.py", config.SANDBOX_IMAGE, timeout_s)


@pytest.mark.slow
def test_container_is_not_root_and_has_no_capabilities(docker_work):
    rc, out, _ = run_in_sandbox(docker_work, (
        "import os\nprint('uid', os.getuid())\n"
        "print([l for l in open('/proc/self/status') if l.startswith('CapEff')][0])"))
    assert rc == 0 and "uid 0" not in out
    assert "CapEff:\t0000000000000000" in out


@pytest.mark.slow
def test_root_filesystem_is_read_only_but_work_and_tmp_are_writable(docker_work):
    rc, out, _ = run_in_sandbox(docker_work, (
        "import pathlib\n"
        "for p in ('/etc/evil', '/usr/evil', '/tmp/ok', '/work/ok'):\n"
        "    try:\n        pathlib.Path(p).write_text('x'); print(p, 'WRITE')\n"
        "    except OSError as e:\n        print(p, 'DENIED')\n"))
    assert rc == 0
    assert "/etc/evil DENIED" in out and "/usr/evil DENIED" in out
    assert "/tmp/ok WRITE" in out and "/work/ok WRITE" in out


@pytest.mark.slow
def test_no_network_at_all(docker_work):
    rc, out, _ = run_in_sandbox(docker_work, (
        "import socket\n"
        "print([n for _, n in socket.if_nameindex()])\n"
        "try:\n    socket.getaddrinfo('pypi.org', 443); print('DNS OK')\n"
        "except OSError:\n    print('DNS BLOCKED')\n"))
    assert rc == 0 and "DNS BLOCKED" in out and "eth0" not in out


@pytest.mark.slow
def test_endless_loop_is_killed_by_the_time_limit(docker_work):
    _, _, timed_out = run_in_sandbox(docker_work, "while True:\n    pass\n", timeout_s=3)
    assert timed_out


@pytest.mark.slow
def test_fork_bomb_is_contained_by_pids_limit(docker_work):
    _, out, _ = run_in_sandbox(docker_work, (
        "import os\nn = 0\n"
        "try:\n"
        "    while n < 5000:\n"
        "        pid = os.fork()\n"
        "        if pid == 0:\n            import time; time.sleep(30); os._exit(0)\n"
        "        n += 1\n"
        "except OSError:\n    pass\n"
        "print('forked', n)\n"
        "os._exit(0)\n"), timeout_s=15)
    forked = int(out.split("forked")[-1].split()[0]) if "forked" in out else 0
    assert forked < config.SANDBOX_PIDS
