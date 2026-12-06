"""Chunker: functions, methods, classes, nesting, decorators, module chunk, broken files."""

from helpers import write_project
from nivaran.indexing.chunker import chunk_file, chunk_project, is_test_file

SRC = '''import os
X = 1


@decorate
def top(a):
    def inner():
        return a
    return inner()


class Shape:
    """A shape."""
    sides = 0

    def __init__(self, n):
        self.n = n

    @property
    def area(self):
        return self.n * 2


async def fetch():
    return 1
'''


def by_id(chunks):
    return {c.qualname: c for c in chunks}


def test_functions_methods_classes():
    c = by_id(chunk_file("pkg/mod.py", SRC))
    assert c["top"].kind == "function"
    assert c["Shape.__init__"].kind == "method"
    assert c["Shape.area"].kind == "method"
    assert c["Shape"].kind == "class"
    assert c["fetch"].kind == "function"
    assert "inner" not in c  # nested functions stay in their parent
    assert "def inner" in c["top"].source


def test_exact_line_ranges_and_decorators():
    c = by_id(chunk_file("pkg/mod.py", SRC))
    assert (c["top"].start_line, c["top"].end_line) == (5, 9)
    assert c["top"].source.startswith("@decorate")
    assert (c["Shape.area"].start_line, c["Shape.area"].end_line) == (19, 21)
    assert c["Shape.area"].source.lstrip().startswith("@property")
    assert c["top"].chunk_id == "pkg/mod.py::top"


def test_class_chunk_excludes_method_bodies():
    cls = by_id(chunk_file("pkg/mod.py", SRC))["Shape"]
    assert "sides = 0" in cls.source and "class Shape" in cls.source
    assert "self.n = n" not in cls.source


def test_module_chunk():
    mod = by_id(chunk_file("pkg/mod.py", SRC))["<module>"]
    assert mod.kind == "module"
    assert "import os" in mod.source and "X = 1" in mod.source
    assert "def top" not in mod.source


def test_broken_file_still_yields_chunks():
    broken = "def ok():\n    return 1\n\ndef bad(:\n    pass\n\ndef also_ok():\n    return 2\n"
    names = {c.qualname for c in chunk_file("b.py", broken)}
    assert "ok" in names


def test_skips_test_files_and_folders(tmp_path):
    write_project(tmp_path, {
        "pkg/a.py": "def f():\n    return 1\n",
        "pkg/test_a.py": "def test_f():\n    pass\n",
        "pkg/a_test.py": "def g():\n    pass\n",
        "conftest.py": "def fixture():\n    pass\n",
        "tests/helper.py": "def h():\n    pass\n",
        ".venv/lib.py": "def v():\n    pass\n",
        "build/x.py": "def b():\n    pass\n",
    })
    files = {c.file for c in chunk_project(tmp_path)}
    assert files == {"pkg/a.py"}
    assert is_test_file("tests/helper.py") and not is_test_file("pkg/a.py")
