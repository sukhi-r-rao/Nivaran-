"""Loader for the Python half of QuixBugs (40 single-function bugs).

QuixBugs layout:
  python_programs/<name>.py           buggy version
  correct_python_programs/<name>.py   fixed version
  python_testcases/test_<name>.py     pytest file (imports buggy or correct via --correct)
"""

from __future__ import annotations

import ast
from pathlib import Path

from .. import config
from .base import Bug, filter_verified

# Helper modules that live next to the programs but are not bugs.
_SKIP = {"node"}


def _top_function(src: str, preferred: str) -> str | None:
    """Name of the function that holds the bug (QuixBugs: same name as the file)."""
    tree = ast.parse(src)
    names = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if preferred in names:
        return preferred
    return names[0] if names else None


def load(root: Path | None = None, verified_only: bool = True) -> list[Bug]:
    """Load the QuixBugs Python bugs (only those in data/quixbugs_verified.txt by default)."""
    root = Path(root or config.QUIXBUGS_DIR)
    progs = root / "python_programs"
    if not progs.is_dir():
        raise FileNotFoundError(
            f"QuixBugs not found at {root}. Run: python scripts/fetch_quixbugs.py"
        )

    bugs: list[Bug] = []
    for path in sorted(progs.glob("*.py")):
        name = path.stem
        if name in _SKIP or name.endswith("_test"):
            continue
        test_file = root / "python_testcases" / f"test_{name}.py"
        if not test_file.exists():
            continue
        buggy = path.read_text(encoding="utf-8")
        fixed_path = root / "correct_python_programs" / f"{name}.py"
        fixed = fixed_path.read_text(encoding="utf-8") if fixed_path.exists() else None
        bugs.append(
            Bug(
                bug_id=f"quixbugs/{name}",
                dataset="quixbugs",
                project_dir=root,
                buggy_file=f"python_programs/{name}.py",
                buggy_src=buggy,
                fixed_src=fixed,
                test_cmd=[f"python_testcases/test_{name}.py"],
                description=f"The function `{name}` returns wrong results for some inputs.",
                buggy_function=_top_function(buggy, name),
            )
        )
    return filter_verified(bugs, "quixbugs") if verified_only else bugs
