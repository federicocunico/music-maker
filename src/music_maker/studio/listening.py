"""Compressed copies of a song's recordings, to listen to from elsewhere."""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

from ..project import Project
from .songs import audio_file

STAGE = "listening"  # beside the steps, so it goes with the other intermediate results
KIND = "audio/webm"


class NotCompressed(Exception):
    """The page asks for the original instead."""


def compressed(project: Project, name: str) -> Path | None:
    """The mix or a stem in Opus, made the first time; None when there is no such recording."""
    source = audio_file(project, name)
    if source is None:
        return None
    folder = project.stage_dir(STAGE)
    # Another recording under the same name, after a step was done again, gets another file.
    target = folder / f"{name}-{source.stat().st_mtime_ns:x}.webm"
    if target.exists():
        return target
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{uuid.uuid4().hex}.tmp"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(source), "-c:a", "libopus", "-b:a", "128k"]
    try:
        made = subprocess.run([*command, "-f", "webm", str(tmp)], capture_output=True, timeout=300)
        if made.returncode:
            raise NotCompressed("This recording could not be compressed.")
        for old in folder.glob(f"{name}-*.webm"):
            old.unlink(missing_ok=True)
        os.replace(tmp, target)
    except (OSError, subprocess.TimeoutExpired):
        raise NotCompressed("This recording could not be compressed.") from None
    finally:
        tmp.unlink(missing_ok=True)
    return target
