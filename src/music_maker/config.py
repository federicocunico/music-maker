"""Folders and default settings."""

from __future__ import annotations

import os
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

REPO = Path(__file__).resolve().parents[2]
PAGE_SECONDS, SHEET_SECONDS = "MUSIC_MAKER_PAGE_SECONDS", "MUSIC_MAKER_SHEET_SECONDS"
SHEET_MEMORY = "MUSIC_MAKER_SHEET_MEMORY"


def workspace_dir() -> Path:
    return Path(os.environ.get("MUSIC_MAKER_WORKSPACE", REPO / "workspace"))


def models_dir() -> Path:
    return Path(os.environ.get("MUSIC_MAKER_MODELS", REPO / "models"))


def in_container() -> bool:
    return bool(os.environ.get("MUSIC_MAKER_SHOWN_WORKSPACE"))


def page_seconds() -> float | None:
    """The longest a page of a sheet may take to be read. Only the server sets it, for what others send."""
    limit = os.environ.get(PAGE_SECONDS)
    return float(limit) if limit else None


def sheet_seconds() -> float | None:
    """The longest a run of a sheet may take in all. Only the server sets it too."""
    limit = os.environ.get(SHEET_SECONDS)
    return float(limit) if limit else None


def sheet_memory() -> int:
    """The most memory that what opens a PDF may take, in bytes: 1 GB.

    Pages are read one at a time, so an honest sheet takes under 200 MB, whatever its length. Five times
    that leaves room for a page with large pictures, and two at once still fit in a computer of 8 GB.
    """
    return int(os.environ.get(SHEET_MEMORY) or 1 << 30)


def in_client() -> bool:
    """Whether this is the installed Windows program, whose user has no developer tools."""
    return bool(os.environ.get("MUSIC_MAKER_CLIENT"))


def start_again(server: bool) -> str:
    """How whoever sees that the studio is closed opens it again: "Start it again ..."."""
    if in_client():
        return "from the Start menu"
    return f"with make {'docker-' if in_container() else ''}{'server' if server else 'studio'}"


def keep_no_memory() -> None:
    """On a Mac, start this program again with the system told to take back at once the large blocks
    of memory that are let go. It keeps them for later, 1.3 GB at the moment when separating
    holds the most, and listens only when a program starts. Its manual does not name this setting:
    where it is not known, that memory is held again and everything else stays the same."""
    if sys.platform == "darwin" and "MallocLargeCache" not in os.environ:
        os.environ["MallocLargeCache"] = "0"
        os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])


def shown(path: Path) -> str:
    """The path as the user knows it.

    In a container the workspace is a folder of the computer, whose place is
    given by ``MUSIC_MAKER_SHOWN_WORKSPACE``.
    """
    outside = os.environ.get("MUSIC_MAKER_SHOWN_WORKSPACE")
    try:
        inside = path.relative_to(workspace_dir())
    except ValueError:
        return str(path)
    if not outside:
        return str(path)
    windows = "\\" in outside or outside[1:2] == ":"
    return str((PureWindowsPath if windows else PurePosixPath)(outside, *inside.parts))


EXPORTER = REPO / "exporter"
MODES = ("quality", "fast")
