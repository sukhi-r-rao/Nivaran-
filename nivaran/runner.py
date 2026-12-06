"""Apply a candidate source file and run the bug's tests in a throwaway copy.

Every run happens in a fresh temp directory, so a bad patch can never damage the
dataset. Two timeouts protect the pipeline from patches that loop forever:
pytest-timeout per test case, and a hard kill of the whole process tree.

Note: this isolates files, not the network or the OS. For untrusted projects
(BugsInPy, uploads when Docker is available) use DockerRunner.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config
from .datasets.base import Bug

PASS, FAIL, ERROR, TIMEOUT = "pass", "fail", "error", "timeout"
IS_WINDOWS = os.name == "nt"

_IGNORE = shutil.ignore_patterns(
    ".git", "__pycache__", "*.pyc", ".pytest_cache", ".venv", "venv", "node_modules",
    # QuixBugs ships Java too; the Python runs don't need it.
    "java_programs", "java_testcases", "correct_java_programs", "*.class", "*.java",
)


@dataclass
class TestResult:
    """Outcome of one pytest run."""

    __test__ = False  # not a pytest test class

    status: str              # pass | fail | error | timeout
    passed: int
    failed: int
    errors: int
    skipped: int
    duration_s: float
    first_failure: str       # short error text, fed back to the LLM
    output_tail: str         # last lines of pytest output, for logs

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> TestResult:
        return cls(**d)


def _parse_junit(path: Path) -> tuple[int, int, int, int, str]:
    if not path.exists():
        return 0, 0, 0, 0, ""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return 0, 0, 0, 0, ""
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = failures = errors = skipped = 0
    first = ""
    for s in suites:
        tests += int(s.get("tests", 0))
        failures += int(s.get("failures", 0))
        errors += int(s.get("errors", 0))
        skipped += int(s.get("skipped", 0))
        if not first:
            for case in s.iter("testcase"):
                for tag in ("failure", "error"):
                    el = case.find(tag)
                    if el is not None:
                        msg = (el.get("message") or "").strip()
                        body = (el.text or "").strip()
                        first = f"{case.get('name')}: {msg}\n{body}"[-3000:]
                        break
                if first:
                    break
    passed = tests - failures - errors - skipped
    return passed, failures, errors, skipped, first


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the process and all its children (process group on POSIX, taskkill /T on Windows)."""
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, check=False)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, OSError):
        pass


def popen_kwargs() -> dict:
    """Platform-specific Popen arguments that put the child in its own process group."""
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def run_process(cmd: list[str], cwd: Path, timeout_s: int, env: dict | None = None
                ) -> tuple[int | None, str, bool, float]:
    """Run a command with a hard timeout. Returns (returncode, output, timed_out, seconds)."""
    start = time.monotonic()
    proc = subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
        **popen_kwargs(),
    )
    try:
        out, _ = proc.communicate(timeout=timeout_s)
        timed_out = False
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out = ""
        timed_out = True
    return proc.returncode, out or "", timed_out, time.monotonic() - start


def make_workdir(project_dir: Path, tmp: Path) -> Path:
    """Copy the project into tmp/proj and return that path."""
    work = tmp / "proj"
    shutil.copytree(project_dir, work, ignore=_IGNORE)
    return work


def write_files(work: Path, files: dict[str, str]) -> None:
    """Write {relative_path: text} into the working copy."""
    for rel, text in files.items():
        p = work / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def classify(returncode: int | None, out: str, timed_out: bool, junit: Path,
             timeout_s: int, duration: float) -> TestResult:
    """Turn a finished pytest process into a TestResult."""
    passed, failed, errors, skipped, first = _parse_junit(junit)
    tail = "\n".join(out.splitlines()[-40:])
    if timed_out:
        status = TIMEOUT
        first = first or f"Test run exceeded {timeout_s}s (possible infinite loop)."
    elif "Timeout" in first or "+++++ Timeout +++++" in out:
        # pytest-timeout: signal method records it in junit; thread method (Windows)
        # dumps stacks and exits the process, so check the raw output too.
        status = TIMEOUT
        first = first or "A test exceeded the per-test timeout (possible infinite loop)."
    elif returncode == 0 and passed > 0 and failed == 0 and errors == 0:
        status = PASS
    elif returncode == 1 or failed > 0:
        status = FAIL
        first = first or tail[-3000:]
    else:
        # Collection error, syntax error in the patch, or no tests ran.
        status = ERROR
        first = first or tail[-3000:]
    return TestResult(status, passed, failed, errors, skipped, round(duration, 2), first, tail)


def pytest_cmd(junit: Path, per_test_timeout_s: int, args: list[str]) -> list[str]:
    """The pytest command line used for every run."""
    return [
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--timeout={per_test_timeout_s}", f"--junitxml={junit}", *args,
    ]


def run_tests(
    bug: Bug,
    candidate_src: str | None = None,
    extra_tests: dict[str, str] | None = None,
    timeout_s: int = config.TEST_TIMEOUT_S,
    per_test_timeout_s: int = config.PER_TEST_TIMEOUT_S,
    target_file: str | None = None,
) -> TestResult:
    """Run the bug's tests with `candidate_src` written to `target_file`.

    candidate_src=None runs the original buggy code. target_file defaults to
    bug.buggy_file. extra_tests is {relative_path: text} of additional test files,
    written into the temp copy and appended to the pytest arguments.
    """
    if bug.meta.get("docker_image"):
        return DockerRunner(bug.meta["docker_image"]).run_tests(
            bug, candidate_src, extra_tests, timeout_s, per_test_timeout_s, target_file)
    with tempfile.TemporaryDirectory(prefix="nivaran_") as tmp:
        work = make_workdir(Path(bug.project_dir), Path(tmp))
        files: dict[str, str] = dict(extra_tests or {})
        if candidate_src is not None:
            files[target_file or bug.buggy_file] = candidate_src
        write_files(work, files)
        junit = Path(tmp) / "report.xml"
        cmd = pytest_cmd(junit, per_test_timeout_s, [*bug.test_cmd, *(extra_tests or {})])
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0",
               "PYTHONIOENCODING": "utf-8"}
        rc, out, timed_out, duration = run_process(cmd, work, timeout_s, env)
        return classify(rc, out, timed_out, junit, timeout_s, duration)


class DockerRunner:
    """Runs a bug's tests inside a Docker container with --network none.

    The project is copied to a temp folder on the host (with the candidate file and
    extra tests written in), mounted at /work, and pytest runs in the image, which
    must already have the project's dependencies installed (see Dockerfile and
    scripts/setup_bugsinpy.py). Same signature and statuses as run_tests().
    """

    def __init__(self, image: str, python: str = "python") -> None:
        self.image = image
        self.python = python

    @staticmethod
    def available() -> bool:
        """True when the docker CLI exists and the daemon answers."""
        if shutil.which("docker") is None:
            return False
        try:
            r = subprocess.run(["docker", "info"], capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return r.returncode == 0

    def run_tests(
        self,
        bug: Bug,
        candidate_src: str | None = None,
        extra_tests: dict[str, str] | None = None,
        timeout_s: int = config.TEST_TIMEOUT_S,
        per_test_timeout_s: int = config.PER_TEST_TIMEOUT_S,
        target_file: str | None = None,
    ) -> TestResult:
        """Same contract as runner.run_tests, executed in the container."""
        with tempfile.TemporaryDirectory(prefix="nivaran_docker_") as tmp:
            work = make_workdir(Path(bug.project_dir), Path(tmp))
            files: dict[str, str] = dict(extra_tests or {})
            if candidate_src is not None:
                files[target_file or bug.buggy_file] = candidate_src
            write_files(work, files)
            name = f"nivaran_{os.getpid()}_{int(time.time() * 1000)}"
            inner = [self.python, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                     f"--timeout={per_test_timeout_s}", "--junitxml=/work/.nivaran_report.xml",
                     *bug.test_cmd, *(extra_tests or {})]
            cmd = ["docker", "run", "--rm", "--name", name, "--network", "none",
                   "-v", f"{work.resolve()}:/work", "-w", "/work",
                   "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONHASHSEED=0",
                   "-e", "PYTHONPATH=/work",
                   self.image, *inner]
            rc, out, timed_out, duration = run_process(cmd, work, timeout_s + 30)
            if timed_out:
                subprocess.run(["docker", "kill", name], capture_output=True, check=False)
            return classify(rc, out, timed_out, work / ".nivaran_report.xml", timeout_s, duration)
