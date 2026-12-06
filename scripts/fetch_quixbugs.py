"""Download QuixBugs at the pinned commit into data/QuixBugs."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nivaran import config

URL = "https://github.com/jkoppel/QuixBugs.git"


def main() -> None:
    dest = config.QUIXBUGS_DIR
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", URL, str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", config.QUIXBUGS_COMMIT], check=True)
    print(f"QuixBugs ready at {dest} (commit {config.QUIXBUGS_COMMIT[:10]})")


if __name__ == "__main__":
    main()
