"""Splicing a function into its file and the unified diff."""

import pytest

from nivaran.indexing.chunker import chunk_file
from nivaran.patching.apply import apply_patch, apply_unified_diff
from nivaran.patching.extract import ParseError

SRC = '''"""Doc."""
import os


class Box:
    @staticmethod
    def size(x):
        return x - 1

    def name(self):
        return "box"


def area(w, h):
    return w + h
'''


def _chunk(qual):
    return next(c for c in chunk_file("m.py", SRC) if c.qualname == qual)


def _apply(tmp_path, qual, code):
    (tmp_path / "m.py").write_text(SRC, encoding="utf-8")
    return apply_patch(tmp_path, _chunk(qual), code)


def test_method_reindented_and_decorator_kept(tmp_path):
    new, diff = _apply(tmp_path, "Box.size", "def size(x):\n    return x + 1\n")
    assert "    @staticmethod\n    def size(x):\n        return x + 1\n" in new
    assert diff.startswith("--- a/m.py\n+++ b/m.py\n")
    assert "-        return x - 1" in diff and "+        return x + 1" in diff


def test_top_level_function(tmp_path):
    new, _ = _apply(tmp_path, "area", "def area(w, h):\n    return w * h\n")
    assert new.endswith("def area(w, h):\n    return w * h\n")


def test_imports_added_after_last_import(tmp_path):
    new, _ = _apply(tmp_path, "area",
                    "import math\n\ndef area(w, h):\n    return math.prod([w, h])\n")
    lines = new.splitlines()
    assert lines[1] == "import os" and lines[2] == "import math"


def test_empty_diff_is_parse_error(tmp_path):
    with pytest.raises(ParseError, match="no change"):
        _apply(tmp_path, "area", "def area(w, h):\n    return w + h\n")


def test_apply_unified_diff_roundtrip(tmp_path):
    new, diff = _apply(tmp_path, "Box.name", "def name(self):\n    return 'crate'\n")
    assert apply_unified_diff(SRC, diff) == new
