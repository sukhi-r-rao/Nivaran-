"""Planted bugs: bugs.yaml is well formed, and a bug diff is applied to a local clone."""

import re
import subprocess

import pytest

from nivaran.datasets import planted

REQUIRED = ("bug_id", "project", "repo_url", "commit", "buggy_file", "buggy_function",
            "bug_type", "description", "test_cmd", "bug_diff")


def test_bugs_yaml_is_well_formed():
    specs = planted.read_specs()
    assert len(specs) >= 32
    ids = [s["bug_id"] for s in specs]
    assert len(ids) == len(set(ids)), "duplicate bug ids"
    for s in specs:
        missing = [k for k in REQUIRED if not s.get(k)]
        assert not missing, f"{s.get('bug_id')}: missing {missing}"
        assert re.fullmatch(r"planted/[a-z]+-\d{2}", s["bug_id"])
        assert re.fullmatch(r"[0-9a-f]{40}", s["commit"])
        assert s["bug_diff"].startswith(f"--- a/{s['buggy_file']}\n+++ b/{s['buggy_file']}\n")
        assert all("::" in t for t in s["test_cmd"])
        name = s["buggy_function"].rsplit(".", 1)[-1]
        assert name not in s["description"], f"{s['bug_id']}: description names the function"


def test_two_projects_and_many_bug_types():
    specs = planted.read_specs()
    assert {s["project"] for s in specs} == {"tdom", "fastopenapi"}
    assert len({s["bug_type"] for s in specs}) >= 10


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def local_project(tmp_path, monkeypatch):
    """A one-file git repository standing in for a planted project."""
    src = tmp_path / "origin"
    (src / "pkg").mkdir(parents=True)
    (src / "pkg" / "calc.py").write_text("def add(a, b):\n    return a + b\n",
                                         encoding="utf-8", newline="\n")
    git("init", "-q", cwd=src)
    git("-c", "user.email=t@t", "-c", "user.name=t", "-c", "core.autocrlf=false",
        "add", ".", cwd=src)
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "clean", cwd=src)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True,
                         text=True, check=True).stdout.strip()
    monkeypatch.setattr(planted, "PLANTED_DIR", tmp_path / "planted")
    return {"bug_id": "planted/demo-01", "project": "demo", "repo_url": str(src),
            "commit": sha, "buggy_file": "pkg/calc.py", "buggy_function": "add",
            "bug_type": "wrong_operator", "description": "adding gives a difference",
            "test_cmd": ["tests/test_calc.py::test_add"],
            "bug_diff": "--- a/pkg/calc.py\n+++ b/pkg/calc.py\n@@ -1,2 +1,2 @@\n"
                        " def add(a, b):\n-    return a + b\n+    return a - b\n"}


def test_materialize_and_to_bug(local_project):
    bug = planted.to_bug(local_project)
    assert "a - b" in bug.buggy_src and "a + b" in bug.fixed_src
    assert bug.dataset == "planted" and bug.buggy_function == "add"
    assert bug.meta["bug_type"] == "wrong_operator"
    # second call reuses the folder; force rebuilds it
    assert planted.materialize(local_project) == bug.project_dir
    assert planted.materialize(local_project, force=True) == bug.project_dir


def test_bad_diff_is_reported_and_cleaned_up(local_project):
    spec = {**local_project, "bug_diff": local_project["bug_diff"].replace("a + b", "a * b")}
    with pytest.raises(RuntimeError, match="does not apply"):
        planted.materialize(spec, force=True)
    assert not planted.buggy_dir(spec).exists()
