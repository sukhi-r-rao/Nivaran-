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
