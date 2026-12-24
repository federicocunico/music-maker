"""The state of a song as the browser shows it, read from its files every time."""

from __future__ import annotations

import contextlib
import os
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import settings, song
from ..pipeline import Step
from ..project import Project
from ..stages.parts import apply_operations
from ..stems import STEMS
from ..storage import read_json
from ..timing import Times, Way
from .queue import Job, Queue, Turn, now, way_of


def disk_size(project: Project) -> int:
    """Bytes taken by all the files of a song."""
    total = 0
    for folder, _, files in os.walk(project.root):
        for name in files:
            with contextlib.suppress(FileNotFoundError):  # a run replaces its files as it goes
                total += os.lstat(os.path.join(folder, name)).st_size
    return total


def summary(project: Project, queue: Queue, turns: dict[Job, Turn] | None = None) -> dict:
    """``turns`` saves asking the queue again for each song of a list."""
    info = project.info
    pipeline, chosen = song.make_pipeline(project), settings.load(project)
    steps = pipeline.steps()
    job = queue.of(project)
    turns = queue.turns() if turns is None else turns
    turn = turns.get(job) if job else None
    ready = is_ready(steps)
    asks = pipeline.ahead(auto=False, steps=steps)[1]
    waiting = None
    if not ready and not chosen.auto and not (job and job.active):
        # A question can be answered once its step has run.
        waiting = asks if any(s.done and s.stage.checkpoint == asks for s in steps) else None
    until, question = pipeline.ahead(chosen.auto or (ready and not (job and job.active)), steps)
    running = job.stage if job and job.state == "running" else None
    if running in until:
        until = until[until.index(running) :]
    report = project.stage_dir("arrange") / "report.json"
    counts = read_json(report) if ready else {}
    way = way_of(chosen, job.device if job else None)
    left = queue.times.left(way, info["duration"], until, now(job))
    before = turn.before[-1].project if turn and turn.before else None
    return {
        "id": project.name,
        "title": info["title"],
        "url": info.get("url"),  # only for a song added from a link
        "duration": info["duration"],
        "size": disk_size(project),
        "mode": chosen.mode,
        "auto": chosen.auto,
        "stages": [{"name": s.stage.name, "title": s.stage.title, "done": s.done} for s in steps],
        "ready": ready,
        "waiting": waiting,
        "confirmed": sorted(s.stage.checkpoint for s in steps if s.confirmed),
        "notes": counts.get("notes"),
        "doubtful": counts.get("doubtful"),
        "job": job.as_json() if job else None,
        # Only its owner may know the name of a song.
        "after": before.info["title"] if before and before.root.parent == project.root.parent else None,
        "before": len(turn.before) if turn else 0,
        # When it is expected to start, and to be ready or to stop at a question: seconds since 1970.
        "startsAt": round(time.time() + turn.starts) if turn else None,
        "endsAt": round(time.time() + turn.ends) if turn else None,
        "stopsAt": question,
        "secondsLeft": round(left),
        "runProgress": run_progress(queue.times, way, info["duration"], job, until, left),
    }


def is_ready(steps: list[Step]) -> bool:
    return all(s.done or s.stage.optional for s in steps)


def goes_on_alone(project: Project) -> None:
    """A finished song with questions nobody answered was made without asking, whatever its
    settings say: what is done to it next must not stop at them."""
    steps = song.make_pipeline(project).steps()
    if is_ready(steps) and any(s.stage.checkpoint and not s.confirmed for s in steps):
        settings.configure(project, auto=True)


def run_progress(
    times: Times, way: Way, length: float, job: Job | None, until: list[str], left: float
) -> float | None:
    """How much of the current run is done, each step counted by the time it is expected to take."""
    if not job or job.state != "running":
        return None
    finished = [name for name in job.seconds if name not in until]
    total = times.left(way, length, finished + until)
    return round(min(max(1 - left / total, 0.0), 1.0), 4) if total > 0 else 0.0


def stems(project: Project) -> list[dict]:
    found = {}
    for folder in stem_folders(project).values():
        if (folder / "stems.json").exists():
            found |= read_json(folder / "stems.json")["stems"]
    return [
        {
            "id": name,
            "kind": stem.kind,
            "name": stem.name,
            "part_of": stem.part_of,
            "seconds": found[name]["seconds"],
            "active": found[name]["active"],
        }
        for name, stem in STEMS.items()
        if name in found
    ]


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
    folder = stem_folders(project).get(STEMS[name].stage) if name in STEMS else None
    file = folder / f"{name}.wav" if folder else None
    return file if file and file.exists() else None


def stem_folders(project: Project) -> dict[str, Path]:
    """Where the song's stems are, by the step that writes them: a split it no longer asks for is left out."""
    mine = {stage.name for stage in song.make_pipeline(project).stages}
    return {s.stage: project.stage_dir(s.stage) for s in STEMS.values() if s.stage in mine}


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
