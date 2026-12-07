"""BugsInPy setup (spec 11.2.2, 2-working-day cap): select, check out, dockerize, verify.

Usage:
    python scripts/setup_bugsinpy.py --projects black,httpie,thefuck,youtube-dl --max 30

For each candidate bug it:
  1. reads bug.info / bug_patch.txt / run_test.sh from the BugsInPy repository,
  2. keeps it only if the gold patch changes exactly one function in one non-test file,
  3. extracts the buggy commit to data/bugsinpy/projects/<project>-<n>/ and the fixed
     file to data/bugsinpy/fixed/<project>-<n>/,
  4. builds (once per project) a Docker image FROM nivaran-base:<python> with the bug's
     requirements.txt,
  5. verifies inside Docker (--network none): buggy fails, gold passes, in under 60 s.
Writes data/bugsinpy/bugs.yaml and data/bugsinpy_verified.txt.

Docker Desktop must be running. Descriptions are generated from the failing test's
error and SHOULD be reviewed by hand (they never name the buggy function or file).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nivaran import config
from nivaran.datasets.base import Bug
from nivaran.indexing.chunker import chunk_file, is_test_file
from nivaran.retrieval.base import exception_line
from nivaran.runner import FAIL, PASS, TIMEOUT, DockerRunner

URL = "https://github.com/soarsmu/BugsInPy.git"
BASE = config.DATA_DIR / "bugsinpy"
DEFAULT_PROJECTS = "black,httpie,thefuck,youtube-dl,tqdm,PySnooper,cookiecutter,sanic"


def sh(*cmd: str, cwd: Path | None = None, check: bool = True) -> str:
    """Run a command and return stdout."""
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr.strip()[:500]}")
    return r.stdout


def read_text_any(path: Path) -> str:
    """Text of a BugsInPy metadata file: UTF-16 (with BOM) or UTF-8, CRLF normalised.

    Several BugsInPy requirements.txt files are saved as UTF-16 by Windows tools.
    """
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n")


def read_info(path: Path) -> dict:
    """Parse key="value" lines of bug.info / project.info."""
    info = {}
    for ln in read_text_any(path).splitlines():
        m = re.match(r'\s*(\w+)\s*=\s*"?(.*?)"?\s*$', ln)
        if m:
            info[m.group(1)] = m.group(2)
    return info


def patch_files(patch: str) -> dict[str, list[tuple[int, int]]]:
    """{file: [(old_start, old_len), ...]} from a unified diff."""
    out: dict[str, list[tuple[int, int]]] = {}
    cur = None
    for ln in patch.splitlines():
        if ln.startswith("--- a/"):
            cur = ln[6:].strip()
            out.setdefault(cur, [])
        m = re.match(r"@@ -(\d+)(?:,(\d+))? ", ln)
        if m and cur:
            out[cur].append((int(m.group(1)), int(m.group(2) or 1)))
    return out


def changed_lines(patch: str) -> list[int]:
    """Old-file line numbers touched by removed lines (or the anchor for pure additions)."""
    lines, old = [], 0
    for ln in patch.splitlines():
        m = re.match(r"@@ -(\d+)", ln)
        if m:
            old = int(m.group(1))
            continue
        if ln.startswith(("---", "+++")) or not old:
            continue
        if ln.startswith("-"):
            lines.append(old)
            old += 1
        elif ln.startswith("+"):
            lines.append(max(old - 1, 1))
        else:
            old += 1
    return lines


def to_pytest_args(run_test: str) -> list[str]:
    """pytest arguments from run_test.sh (pytest or unittest style)."""
    args: list[str] = []
    for ln in run_test.splitlines():
        ln = ln.strip()
        m = re.search(r"(?:python3? -m )?pytest\s+(.*)", ln)
        if m:
            args += [a for a in m.group(1).split() if not a.startswith("-")]
            continue
        m = re.search(r"python3? -m unittest\s+(?:-q\s+)?([\w.]+)", ln)
        if m:
            parts = m.group(1).split(".")
            # tests.test_x.TestC.test_m -> tests/test_x.py::TestC::test_m
            for i in range(len(parts), 0, -1):
                if parts[i - 1].startswith("test") and (i == len(parts) or
                                                        parts[i][:1].isupper()):
                    args.append("/".join(parts[:i]) + ".py" + "".join(
                        "::" + p for p in parts[i:]))
                    break
    return args


def extract_commit(repo: Path, commit: str, dest: Path) -> None:
    """Write the tree of `commit` into dest (no .git)."""
    data = subprocess.run(["git", "-C", str(repo), "archive", "--format=zip", commit],
                          capture_output=True, check=True).stdout
    zipfile.ZipFile(io.BytesIO(data)).extractall(dest)


def build_image(project: str, pyver: str, requirements: Path) -> str:
    """Build nivaran-base:<py> and an image for this exact requirements.txt.

    Bugs of one project pin different versions (e.g. pytest 3 vs 5), so the image is keyed
    by the requirements' content; bugs with identical requirements share it.
    """
    short = ".".join(pyver.split(".")[:2])
    base = f"nivaran-base:{short}"
    if sh("docker", "images", "-q", base, check=False).strip() == "":
        sh("docker", "build", "-t", base, "--build-arg", f"PYTHON_VERSION={short}",
           str(config.ROOT))
    req = read_text_any(requirements) if requirements.exists() else ""
    digest = hashlib.sha256(req.strip().encode()).hexdigest()[:10]
    tag = f"nivaran-bugsinpy-{project.lower()}:{short}-{digest}"
    if sh("docker", "images", "-q", tag, check=False).strip():
        return tag
    # `docker run` + `docker commit` instead of `docker build`: BuildKit resolves the local
    # base image against Docker Hub and can hang on it; run/commit never touches a registry.
    # One package at a time: an old pin that no longer installs must not block the others,
    # and each install gets 10 minutes (one hung pip install once stalled the setup for hours).
    # The project may pin an old pytest, so pytest-timeout is then re-picked to match it.
    script = (
        "cat > /tmp/req.txt && touch /tmp/pip_failed.txt && "
        "grep -vE '^[[:space:]]*(#|$|-e )' /tmp/req.txt | while read -r pkg; do "
        'timeout 600 pip install -q --default-timeout 60 "$pkg" >/dev/null 2>&1 '
        '|| echo "$pkg" >> /tmp/pip_failed.txt; '
        "done; V=$(python -c 'import pytest; print(pytest.__version__)') && "
        "pip uninstall -y -q pytest-timeout >/dev/null 2>&1; "
        'timeout 600 pip install -q "pytest==$V" pytest-timeout >/dev/null 2>&1; '
        "cat /tmp/pip_failed.txt")
    name = f"nivaran-setup-{digest}"
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    r = subprocess.run(["docker", "run", "-i", "--name", name, base,
                        "sh", "-c", script], input=req, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=3600)
    try:
        if r.returncode != 0:
            raise RuntimeError(f"installing requirements for {tag} failed: "
                               f"{r.stderr.strip()[-500:]}")
        # The container's command was the install script: reset it to the base default.
        sh("docker", "commit", "--change", 'CMD ["python3"]', name, tag)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    if r.stdout.split():
        print(f"  {tag}: could not install {', '.join(r.stdout.split())}")
    return tag


def describe(result_text: str, test: str) -> str:
    """One-sentence symptom description (no function or file names of the source)."""
    exc = exception_line(result_text) or "a wrong result"
    name = test.split("::")[-1]
    return f"The behaviour checked by `{name}` is wrong: it fails with {exc[:200]}"


def process_bug(project: str, n: str, repo: Path, bdir: Path) -> dict | None:
    """Select, extract, dockerize and verify one bug; None if it is not usable."""
    info = read_info(bdir / "bug.info")
    patch = read_text_any(bdir / "bug_patch.txt")
    files = [f for f in patch_files(patch) if f.endswith(".py") and not is_test_file(f)]
    if len(files) != 1 or len(patch_files(patch)) != 1:
        return None
    rel = files[0]
    bug_key = f"{project}-{n}"
    proj = BASE / "projects" / bug_key
    if not proj.exists():
        extract_commit(repo, info["buggy_commit_id"], proj)
        # As BugsInPy's own checkout does: buggy source, but the fixed commit's version
        # of the bug's test files (the failing test is usually added by the fix).
        for test_file in filter(None, info.get("test_file", "").split(";")):
            text = sh("git", "-C", str(repo), "show",
                      f"{info['fixed_commit_id']}:{test_file.strip()}", check=False)
            if text:
                (proj / test_file.strip()).parent.mkdir(parents=True, exist_ok=True)
                (proj / test_file.strip()).write_text(text, encoding="utf-8", newline="\n")
    src =(proj / rel).read_text(encoding="utf-8", errors="replace")
    funcs = {c.qualname for c in chunk_file(rel, src) if c.kind in ("function", "method")
             for ln in changed_lines(patch) if c.start_line <= ln <= c.end_line}
    if len(funcs) != 1:
        return None
    fixed = BASE / "fixed" / bug_key / Path(rel).name
    fixed.parent.mkdir(parents=True, exist_ok=True)
    fixed.write_text(sh("git", "-C", str(repo), "show", f"{info['fixed_commit_id']}:{rel}"),
                     encoding="utf-8")
    test_cmd = to_pytest_args(read_text_any(bdir / "run_test.sh"))
    if not test_cmd:
        return None
    image = build_image(project, info.get("python_version", "3.8"), bdir / "requirements.txt")
    bug = Bug(f"bugsinpy/{bug_key}", "bugsinpy", proj, rel, src,
              fixed.read_text(encoding="utf-8"), test_cmd, "", funcs.pop(),
              {"docker_image": image})
    runner = DockerRunner(image)
    buggy = runner.run_tests(bug)
    gold = runner.run_tests(bug, bug.fixed_src)
    ok = buggy.status in (FAIL, TIMEOUT) and gold.status == PASS and gold.duration_s < 60
    print(f"{'OK ' if ok else 'BAD'} {bug.bug_id:28s} buggy={buggy.status} gold={gold.status}")
    if not ok:
        return None
    return {"bug_id": bug.bug_id, "project": project, "bug_number": int(n),
            "python_version": info.get("python_version"), "docker_image": image,
            "project_dir": proj.relative_to(config.ROOT).as_posix(), "buggy_file": rel,
            "fixed_file": fixed.relative_to(config.ROOT).as_posix(),
            "buggy_function": bug.buggy_function, "test_cmd": test_cmd,
            "description": describe(buggy.first_failure, test_cmd[0])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--projects", default=DEFAULT_PROJECTS)
    ap.add_argument("--max", type=int, default=30)
    args = ap.parse_args()
    if not DockerRunner.available():
        sys.exit("Docker is not running. Start Docker Desktop and try again.")
    bip = BASE / "BugsInPy"
    if not bip.exists():
        BASE.mkdir(parents=True, exist_ok=True)
        sh("git", "clone", "-q", URL, str(bip))
    specs: list[dict] = []
    for project in args.projects.split(","):
        pdir = bip / "projects" / project
        if not pdir.exists():
            print(f"skip {project}: not in BugsInPy")
            continue
        url = read_info(pdir / "project.info")["github_url"]
        repo = BASE / "repos" / project
        if not repo.exists():
            sh("git", "clone", "-q", url, str(repo))
        for bdir in sorted((pdir / "bugs").iterdir(), key=lambda p: int(p.name)):
            if len(specs) >= args.max:
                break
            try:
                spec = process_bug(project, bdir.name, repo, bdir)
            except Exception as e:
                print(f"BAD bugsinpy/{project}-{bdir.name}: {e}")
                spec = None
            if spec:
                specs.append(spec)
    (BASE / "bugs.yaml").write_text(yaml.safe_dump(specs, sort_keys=False), encoding="utf-8")
    (config.DATA_DIR / "bugsinpy_verified.txt").write_text(
        "".join(s["bug_id"] + "\n" for s in specs), encoding="utf-8")
    print(f"\nVerified BugsInPy bugs: {len(specs)} from "
          f"{len({s['project'] for s in specs})} projects")
    if len(specs) < 10:
        print("Fewer than 10 bugs: per the spec, switch to planted bugs (target 25).")


if __name__ == "__main__":
    main()
