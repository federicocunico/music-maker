"""The separated instruments as files to take away: one mixed MP3, or a zip with one for each."""

from __future__ import annotations

import re
import subprocess
import threading
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..audio import read_audio, write_audio
from ..project import Project
from ..storage import remove_tree

NAMES = {
    "guitar": "Guitar",
    "bass": "Bass",
    "drums": "Drums",
    "lead_vocals": "Voice",
    "backing_vocals": "Backing vocals",
    "other": "Everything else",
    "piano": "Piano",
}
BITRATE = "320k"
PEAK = 0.98  # a louder mix is lowered to this, which leaves room for what MP3 adds


class Cancelled(Exception):
    """Nobody is waiting for the file any more."""


class Failed(Exception):
    """The file could not be made. The message is shown to the user."""


def make(
    project: Project,
    kind: str,
    stems: list[str],
    progress: Callable[[float], None],
    stop: threading.Event,
) -> Path:
    """A "mix" or the "tracks" of these stems, in a new folder of the workspace. Progress goes from 0 to 1."""
    folder = project.root.parent / f".stems-{uuid.uuid4().hex}"
    stems = [name for name in NAMES if name in stems]  # in the order of the screen
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", project.info["title"])[:100]
    sources = [project.stage_dir("separate") / f"{name}.wav" for name in stems]
    seconds = project.info["duration"]
    try:
        folder.mkdir()
        if kind == "mix":
            names = " + ".join(NAMES[s] for s in stems)
            result = folder / f"{title} ({names[:100]}).mp3"
            mixed = _add(sources, stems, folder / "mixed.wav", stop)
            _encode(mixed, result, names, seconds, progress, stop)
            mixed.unlink()
        else:
            result = folder / f"{title} (stems).zip"
            with zipfile.ZipFile(result, "w", zipfile.ZIP_STORED) as z:  # MP3 does not shrink
                for i, (name, source) in enumerate(zip(stems, sources, strict=True)):
                    track = folder / f"{NAMES[name]}.mp3"
                    _encode(
                        source,
                        track,
                        NAMES[name],
                        seconds,
                        lambda done, i=i: progress((i + done) / len(stems)),
                        stop,
                    )
                    z.write(track, track.name)
                    track.unlink()
        progress(1.0)
    except OSError as e:
        remove_tree(folder)
        raise Failed(f"Could not write the file: {e.strerror or e}") from None
    except BaseException:
        remove_tree(folder)
        raise
    return result


def _add(sources: list[Path], stems: list[str], out: Path, stop: threading.Event) -> Path:
    """The stems added at their own volume, lowered only as far as needed not to clip."""
    total, rate = None, 0
    for name, source in zip(stems, sources, strict=True):
        if stop.is_set():
            raise Cancelled
        try:
            audio, rate = read_audio(source)
        except RuntimeError:  # soundfile's own errors
            raise Failed(f"Could not read {NAMES[name]}. Its recording may be damaged.") from None
        total = audio if total is None else total + audio
    peak = float(np.abs(total).max())
    write_audio(out, total * (PEAK / peak) if peak > PEAK else total, rate)
    return out


def _encode(
    source: Path,
    target: Path,
    name: str,
    seconds: float,
    progress: Callable[[float], None],
    stop: threading.Event,
) -> None:
    command = ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    command += ["-i", str(source), "-c:a", "libmp3lame", "-b:a", BITRATE, str(target)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
        said = ""
        try:
            for line in process.stdout:
                if stop.is_set():
                    raise Cancelled
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit():
                    progress(min(int(value) / 1e6 / seconds, 1.0))
                elif not value:
                    said = line.strip()
        except BaseException:
            process.kill()
            raise
    if process.returncode != 0:
        reason = said.replace(str(source), name).replace(str(target), name)
        raise Failed(f"Could not encode {name}: {reason or 'ffmpeg failed'}")
