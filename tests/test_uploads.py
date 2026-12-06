"""Uploaded projects: archive checks, Docker requirement, sandboxed test run."""

import io
import zipfile

import pytest

from nivaran import sandbox
from nivaran.datasets.upload import (
    UploadError,
    bug_from_upload,
    parse_test_cmd,
    safe_extract,
    sandbox_upload,
)
from nivaran.runner import run_tests

PROJECT = {
    "proj/calc.py": "def add(a, b):\n    return a - b\n",
    "proj/test_calc.py": "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
}


def make_zip(files: dict[str, str], symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (0o120777 << 16)
            zf.writestr(info, "/etc/passwd")
    return buf.getvalue()


def test_extracts_single_top_folder(tmp_path):
    root = safe_extract(make_zip(PROJECT), tmp_path)
    assert root.name == "proj" and (root / "calc.py").exists()


@pytest.mark.parametrize("name", ["../evil.py", "/abs/evil.py", "a/../../evil.py"])
def test_rejects_path_traversal(tmp_path, name):
    with pytest.raises(UploadError, match="outside the folder"):
        safe_extract(make_zip({name: "x = 1\n"}), tmp_path)


def test_rejects_symlinks(tmp_path):
    with pytest.raises(UploadError, match="symbolic link"):
        safe_extract(make_zip(PROJECT, symlink="proj/link"), tmp_path)


def test_rejects_zip_bomb(tmp_path, monkeypatch):
    monkeypatch.setattr("nivaran.datasets.upload.MAX_UNPACKED", 10)
    with pytest.raises(UploadError, match="unpacks to more than"):
        safe_extract(make_zip(PROJECT), tmp_path)


def test_rejects_non_zip_and_missing_description(tmp_path):
    with pytest.raises(UploadError, match=r"not a valid .zip"):
        safe_extract(b"not a zip", tmp_path)
    with pytest.raises(UploadError, match="description is required"):
        bug_from_upload(make_zip(PROJECT), "  ", "pytest", tmp_path)


def test_parse_test_cmd():
    assert parse_test_cmd("python -m pytest tests -k add") == ["tests", "-k", "add"]
    assert parse_test_cmd("pytest") == []


def test_upload_needs_docker(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda refresh=False: False)
    bug = bug_from_upload(make_zip(PROJECT), "add subtracts", "pytest", tmp_path)
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox_upload(bug)


@pytest.mark.slow
def test_upload_runs_in_sandbox(tmp_path):
    if not sandbox.available():
        pytest.skip("Docker is not running")
    bug = sandbox_upload(bug_from_upload(make_zip(PROJECT), "add subtracts", "pytest",
                                         tmp_path))
    assert bug.meta["docker_image"] == sandbox.ensure_sandbox_image()
    res = run_tests(bug)
    assert res.status == "fail" and res.failed == 1
    fixed = run_tests(bug, "def add(a, b):\n    return a + b\n", target_file="calc.py")
    assert fixed.status == "pass"
