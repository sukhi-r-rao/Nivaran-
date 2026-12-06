"""Bug datasets: QuixBugs, BugsInPy, planted bugs (and uploads from the app)."""

from __future__ import annotations

from .base import Bug


def load_dataset(name: str, verified_only: bool = True) -> list[Bug]:
    """Load a dataset by name: quixbugs | bugsinpy | planted."""
    if name == "quixbugs":
        from . import quixbugs
        return quixbugs.load(verified_only=verified_only)
    if name == "bugsinpy":
        from . import bugsinpy
        return bugsinpy.load(verified_only=verified_only)
    if name == "planted":
        from . import planted
        return planted.load(verified_only=verified_only)
    raise ValueError(f"unknown dataset {name!r}")


__all__ = ["Bug", "load_dataset"]
