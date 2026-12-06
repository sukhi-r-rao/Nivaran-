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
    dest = Path(dest).resolve()
    for n in zf.namelist():
        p = PurePosixPath(n.replace("\\", "/"))
        target = (dest / Path(*p.parts)).resolve() if p.parts else dest
        if p.is_absolute() or ".." in p.parts or not str(target).startswith(str(dest)):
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
