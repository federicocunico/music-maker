"""The state of a song as the browser shows it, read from its files every time."""

from __future__ import annotations

import contextlib
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import checkpoints, song
from ..pipeline import Decisions
from ..project import Project
from ..stages.lead_rhythm import LEAD, RHYTHM
from ..stages.parts import apply_operations
from ..storage import read_json
from ..timing import seconds_left
from .computer import device
from .jobs import Jobs

# Stems a listener cares about, and the kind of instrument each one mostly holds.
STEMS = {
    "guitar": "guitar",
    LEAD: "guitar",
    RHYTHM: "guitar",
    "bass": "bass",
    "drums": "drums",
    "lead_vocals": "voice",
    "backing_vocals": "backing_voice",
    "other": "other",
    "piano": "piano",
}


def stage_rows(project: Project) -> list[tuple[str, bool]]:
    return [(name, state != "pending") for name, state in song.make_pipeline(project).status()]


def disk_size(project: Project) -> int:
    """Bytes taken by all the files of a song."""
    total = 0
    for folder, _, files in os.walk(project.root):
        for name in files:
            with contextlib.suppress(FileNotFoundError):  # a run replaces its files as it goes
                total += os.lstat(os.path.join(folder, name)).st_size
    return total


def summary(project: Project, jobs: Jobs) -> dict:
    info = project.info
    rows = stage_rows(project)
    job = jobs.of(project.name)
    mode = job.mode if job else song.saved_settings(project)["mode"]
    ready = all(done for name, done in rows if name not in song.OPTIONAL)
    waiting = None
    if not ready and not (job and job.active):
        waiting = open_question(project, [name for name, done in rows if done])
    pending = [name for name, done in rows if not done]
    running = job.stage if job and job.state == "running" else None
    if running in pending:
        pending = pending[pending.index(running) :]
    until = pending
    if job and not job.auto:
        until = pending[: first_stop(project, pending)]
    report = project.stage_dir("arrange") / "report.json"
    counts = read_json(report) if ready else {}
    where = (job.device if job else None) or device(wait=False) or "cuda"
    fraction = job.fraction if job else 0.0
    left = seconds_left(project, mode, until, device=where, running=running, fraction=fraction)
    return {
        "id": project.name,
        "title": info["title"],
        "url": info.get("url"),  # only for a song added from a link
        "duration": info["duration"],
        "size": disk_size(project),
        "mode": mode,
        "stages": [{"name": n, "title": song.TITLES[n], "done": d} for n, d in rows],
        "ready": ready,
        "waiting": waiting,
        "confirmed": sorted(Decisions(project).all()),
        "notes": counts.get("notes"),
        "doubtful": counts.get("doubtful"),
        "job": job.as_json() if job else None,
        "after": jobs.ahead_of(job) if job and job.state == "queued" else None,
        "secondsLeft": round(left),
        "runProgress": run_progress(project, job, mode, until, where, left),
    }


def run_progress(project: Project, job, mode: str, until: list[str], where: str, left: float) -> float | None:
    """How much of the current run is done, each step counted by the time it is expected to take."""
    if not job or job.state != "running":
        return None
    finished = [name for name in job.seconds if name not in until]
    total = seconds_left(project, mode, finished + until, device=where)
    return round(min(max(1 - left / total, 0.0), 1.0), 4) if total > 0 else 0.0


def open_question(project: Project, done: list[str]) -> str | None:
    """The question the run stopped at. One that an automatic run went past is not open."""
    name = next((s.checkpoint for s in song.KNOWN_STAGES if done and s.name == done[-1]), None)
    question = checkpoints.load(project, name) if name else None
    return name if question and not question.confirmed else None


def first_stop(project: Project, pending: list[str]) -> int:
    """How many pending stages run before the next question."""
    answered = Decisions(project).all()
    for i, stage in enumerate(pending):
        checkpoint = next(s.checkpoint for s in song.KNOWN_STAGES if s.name == stage)
        if checkpoint and checkpoint not in answered:
            return i + 1
    return len(pending)


def stems(project: Project) -> list[dict]:
    file = project.stage_dir("separate") / "stems.json"
    if not file.exists():
        return []
    found = read_json(file)["stems"]
    folder = split_folder(project)
    if folder and (folder / "stems.json").exists():
        found |= read_json(folder / "stems.json")["stems"]
    return [
        {"id": name, "kind": kind, "seconds": found[name]["seconds"], "active": found[name]["active"]}
        for name, kind in STEMS.items()
        if name in found
    ]


def split_folder(project: Project) -> Path | None:
    """Where lead and rhythm are, for a song that has them apart."""
    return project.stage_dir("lead_rhythm") if song.saved_settings(project).get("lead_rhythm") else None


def accepted_notes(project: Project) -> list[dict]:
    """The notes the parts question is about, with the second choice of doubtful ones."""
    doubtful = read_json(project.stage_dir("parts") / "assignment.json")["doubtful"]
    return [
        {"on": n["onset"], "off": n["offset"], "pitch": n["pitch"], "second": doubtful[n["id"]]}
        for n in read_json(project.stage_dir("consensus") / "notes.json")["notes"]
        if n["accepted"]
    ]


def owners(project: Project, value: dict) -> list[str | None]:
    """The part of each of those notes under this answer."""
    notes = read_json(project.stage_dir("consensus") / "notes.json")["notes"]
    assignment = read_json(project.stage_dir("parts") / "assignment.json")
    after = apply_operations(notes, assignment, value["operations"])
    return [owner for owner, note in zip(after, notes, strict=True) if note["accepted"]]


def audio_file(project: Project, name: str) -> Path | None:
    """The mix or one stem. Only known names are accepted, never a path."""
    if name == "mix":
        return project.mix
    folder = split_folder(project) if name in (LEAD, RHYTHM) else project.stage_dir("separate")
    if name not in STEMS or folder is None:
        return None
    file = folder / f"{name}.wav"
    return file if file.exists() else None


def peaks(file: Path, start: float, end: float | None, points: int) -> list[float]:
    """Loudest sample of each slice, 0..1."""
    return list(_peaks(str(file), file.stat().st_mtime_ns, start, end, points))


@lru_cache(maxsize=256)
def _peaks(file: str, _changed: int, start: float, end: float | None, points: int) -> tuple[float, ...]:
    with sf.SoundFile(file) as f:
        first = min(max(0, int(start * f.samplerate)), f.frames)
        last = f.frames if end is None else min(f.frames, max(first, int(end * f.samplerate)))
        f.seek(first)
        loud = np.abs(f.read(last - first, dtype="int16", always_2d=True).astype(np.int32)).max(axis=1)
    if len(loud) == 0:
        return (0.0,) * points
    edges = np.linspace(0, len(loud), points, endpoint=False).astype(int)
    return tuple(np.round(np.maximum.reduceat(loud, edges) / 32768, 3).tolist())
