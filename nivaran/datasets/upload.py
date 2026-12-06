"""Turn an uploaded .zip project into a Bug (dataset 'upload')."""

from __future__ import annotations

import io
import shlex
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from .base import Bug

MAX_FILES = 5000
MAX_BYTES = 50 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024  # zip-bomb guard


class UploadError(ValueError):
    """The archive was rejected; the message is shown to the user."""


def safe_extract(data: bytes, dest: Path) -> Path:
    """Extract a zip, rejecting path traversal and >5,000 files; returns the project root."""
    if len(data) > MAX_BYTES:
        raise UploadError("The archive is larger than 50 MB.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise UploadError("The file is not a valid .zip archive.") from None
    names = [n for n in zf.namelist() if not n.endswith("/")]
    if len(names) > MAX_FILES:
        raise UploadError(f"The archive has {len(names)} files; the limit is {MAX_FILES}.")
    if sum(i.file_size for i in zf.infolist()) > MAX_UNPACKED:
        raise UploadError("The archive unpacks to more than 200 MB.")
    dest = Path(dest).resolve()
    for info in zf.infolist():
        n = info.filename
        if (info.external_attr >> 16) & 0o170000 == 0o120000:
            raise UploadError(f"Rejected: the archive contains a symbolic link ({n}).")
        p = PurePosixPath(n.replace("\\", "/"))
        target = (dest / Path(*p.parts)).resolve() if p.parts else dest
        if p.is_absolute() or ".." in p.parts or not target.is_relative_to(dest):
            raise UploadError(f"Rejected: the archive contains a path outside the folder ({n}).")
    zf.extractall(dest)
    entries = [e for e in dest.iterdir() if not e.name.startswith(("__MACOSX", "."))]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return dest


def parse_test_cmd(cmd: str) -> list[str]:
    """'pytest tests/test_x.py -k foo' -> ['tests/test_x.py', '-k', 'foo']."""
    parts = shlex.split(cmd or "pytest", posix=True)
    if parts[:3] == ["python", "-m", "pytest"]:
        parts = parts[3:]
    elif parts[:1] == ["pytest"]:
        parts = parts[1:]
    return parts


def bug_from_upload(data: bytes, description: str, test_cmd: str,
                    workdir: Path | None = None) -> Bug:
    """Extract the archive to a temp folder and build an upload Bug."""
    if not description.strip():
        raise UploadError("A bug description is required.")
    root = Path(workdir or tempfile.mkdtemp(prefix="nivaran_upload_"))
    project = safe_extract(data, root)
    if not any(project.rglob("*.py")):
        raise UploadError("The archive contains no Python files.")
    return Bug(bug_id=f"upload/{project.name}", dataset="upload", project_dir=project,
               buggy_file="", buggy_src="", fixed_src=None,
               test_cmd=parse_test_cmd(test_cmd), description=description.strip())


def sandbox_upload(bug: Bug) -> Bug:
    """Make an uploaded project's tests run only in the Docker sandbox.

    Uploads are untrusted code, so Docker is required (SandboxUnavailable otherwise). A
    requirements.txt at the project root is installed into a per-content image during
    `docker build`; the tests then run in that image with --network none.
    """
    from .. import sandbox
    sandbox.require()
    req = Path(bug.project_dir) / "requirements.txt"
    if req.is_file():
        bug.meta["docker_image"] = sandbox.image_with_requirements(
            req.read_text(encoding="utf-8", errors="replace"))
    else:
        bug.meta["docker_image"] = sandbox.ensure_sandbox_image()
    return bug
