"""Shared fixtures: an isolated cache/results dir and a small buggy project."""

from __future__ import annotations

import pytest

from helpers import CALC, write_project
from nivaran import config
from nivaran.datasets.base import Bug
from nivaran.indexing import cache


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Cache and results go to a temp folder; in-process index memo is cleared."""
    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "_cache")
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "_results")
    cache.clear_memo()
    yield
    cache.clear_memo()


@pytest.fixture
def calc_bug(tmp_path) -> Bug:
    root = write_project(tmp_path / "calc_proj", CALC)
    src = (root / "calc/ops.py").read_text(encoding="utf-8")
    fixed = src.replace("return a - b", "return a + b")
    return Bug("planted/calc-01", "planted", root, "calc/ops.py", src, fixed,
               ["tests/test_api.py"], "Summing a list of numbers gives a wrong total.",
               "add")

