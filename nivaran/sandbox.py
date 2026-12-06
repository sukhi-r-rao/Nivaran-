"""Docker sandbox for untrusted code: uploaded projects, agent snippets, optionally all tests.

Every container gets the same hardening: no network, CPU / memory / process limits, all
Linux capabilities dropped, no privilege escalation, a read-only root filesystem (only the
mounted project folder and a small /tmp are writable) and automatic removal.

Images:
  nivaran-sandbox:3.14   docker/sandbox.Dockerfile — pytest + the benchmark projects' test
                         dependencies; used for snippets, uploads and NIVARAN_SANDBOX_ALL.
  per-bug images         BugsInPy bugs carry their own image in bug.meta["docker_image"].
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import time
from functools import lru_cache
from pathlib import Path

from . import config

ROOT = Path(__file__).resolve().parent.parent
SANDBOX_DOCKERFILE = ROOT / "docker" / "sandbox.Dockerfile"


class SandboxUnavailable(RuntimeError):
    """Docker is required for this operation but is not running."""


@lru_cache(maxsize=1)
def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def available(refresh: bool = False) -> bool:
    """True when the docker CLI exists and the daemon answers (cached per process)."""
    if refresh:
        _docker_ok.cache_clear()
    return _docker_ok()


def require() -> None:
    """Raise SandboxUnavailable with a helpful message when Docker is not running."""
    if not available():
        raise SandboxUnavailable(
            "The Docker sandbox is required but Docker is not running. Start Docker Desktop "
            "(or the docker daemon) and try again.")


def container_name(prefix: str = "nivaran") -> str:
    return f"{prefix}_{os.getpid()}_{int(time.time() * 1000)}"


def docker_run_args(image: str, work: Path, name: str,
                    env: dict[str, str] | None = None) -> list[str]:
    """`docker run` arguments (up to and including the image) with all hardening flags."""
    args = ["docker", "run", "--rm", "--name", name,
            "--network", "none",
            "--cpus", str(config.SANDBOX_CPUS),
            "--memory", config.SANDBOX_MEMORY, "--memory-swap", config.SANDBOX_MEMORY,
            "--pids-limit", str(config.SANDBOX_PIDS),
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--read-only", "--tmpfs", "/tmp:rw,nosuid,size=256m",
            "-v", f"{Path(work).resolve()}:/work", "-w", "/work",
            "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONHASHSEED=0",
            "-e", "PYTHONPATH=/work", "-e", "HOME=/tmp"]
    if hasattr(os, "getuid"):  # Linux/macOS: match the host user so /work stays writable
        args += ["--user", f"{os.getuid()}:{os.getgid()}"]
    for k, v in (env or {}).items():
        args += ["-e", f"{k}={v}"]
    return [*args, image]


def kill(name: str) -> None:
    subprocess.run(["docker", "kill", name], capture_output=True, check=False)


def image_exists(image: str) -> bool:
    r = subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False)
    return r.returncode == 0


def ensure_sandbox_image(image: str | None = None) -> str:
    """Build the default sandbox image from docker/sandbox.Dockerfile if it is missing."""
    image = image or config.SANDBOX_IMAGE
    require()
    if not image_exists(image):
        r = subprocess.run(["docker", "build", "-t", image, "-f", str(SANDBOX_DOCKERFILE),
                            str(SANDBOX_DOCKERFILE.parent)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError(f"Building {image} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return image


def image_with_requirements(requirements: str, base: str | None = None) -> str:
    """An image = sandbox image + `pip install -r requirements` (built once per content).

    Installing needs the network, so it happens in `docker build` (isolated from the host);
    the tests themselves still run with --network none.
    """
    base = ensure_sandbox_image(base)
    digest = hashlib.sha256((base + "\n" + requirements).encode()).hexdigest()[:16]
    tag = f"nivaran-upload:{digest}"
    if image_exists(tag):
        return tag
    import tempfile
    with tempfile.TemporaryDirectory(prefix="nivaran_build_") as tmp:
        (Path(tmp) / "requirements.txt").write_text(requirements, encoding="utf-8")
        (Path(tmp) / "Dockerfile").write_text(
            f"FROM {base}\nCOPY requirements.txt /tmp/requirements.txt\n"
            "RUN pip install --no-cache-dir -r /tmp/requirements.txt\n", encoding="utf-8")
        r = subprocess.run(["docker", "build", "-t", tag, tmp], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Installing the project's requirements.txt failed:\n"
                           f"{(r.stdout + r.stderr)[-3000:]}")
    return tag


def image_for(bug) -> str:
    """The image a bug's code runs in: its own (BugsInPy, uploads) or the sandbox image."""
    return bug.meta.get("docker_image") or config.SANDBOX_IMAGE


def run_python(work: Path, script: str, image: str, timeout_s: int) -> tuple[int, str, bool]:
    """Run `python <script>` in the sandbox with `work` mounted at /work.

    Returns (exit code, combined output, timed out).
    """
    from .runner import run_process
    require()
    name = container_name("nivaran_snip")
    # coreutils `timeout` inside the container enforces the limit precisely (exit 124);
    # the outer limit only covers container start-up and a hung daemon.
    cmd = [*docker_run_args(image, work, name), "timeout", "-s", "KILL", str(timeout_s),
           "python", script]
    rc, out, timed_out, _ = run_process(cmd, work, timeout_s + 30)
    if timed_out:
        kill(name)
    return rc, out, timed_out or rc in (124, 137)
