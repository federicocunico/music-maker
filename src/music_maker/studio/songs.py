"""The state of a song as the browser shows it, read from its files every time."""

from __future__ import annotations

import copy
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from .. import settings, song
from ..project import SOUND, Project
from ..stages.parts import apply_operations
from ..stems import STEMS
from ..storage import folder_size, read_json
from .queue import Job, Queue, Turn, way_of
from .review import still_open, with_surroundings

UNREAD = 200  # points from the top of a page: a title and the first staff


def summary(project: Project, queue: Queue, turns: dict[Job, Turn] | None = None) -> dict:
    """``turns`` saves asking the queue again for each song of a list."""
    info = project.info
    job = queue.of(project)
    turns = queue.turns() if turns is None else turns
    turn = turns.get(job) if job else None
    # As it is now, before the files are read: a run that stops at a question meanwhile
    # would be told as stopped, but at no question.
    job = copy.copy(job)
    pipeline, chosen = song.make_pipeline(project), settings.load(project)
    steps = pipeline.steps()
    ready, alone = song.is_ready(steps), song.goes_alone(chosen, steps)
    until, question = pipeline.ahead(alone, steps)
    # A question can be answered once its step has run.
    asked = any(s.done and s.stage.checkpoint == question for s in steps)
    waiting = question if asked and not (job and job.active) else None
    running = job.stage if job and job.state == "running" else None
    if running in until:
        until = until[until.index(running) :]
    report = project.stage_dir("arrange") / "report.json"
    counts = read_json(report) if ready else {}
    doubtful = counts.get("doubtful")
    if ready and not project.has_sound:
        # Its doubts are settled in the versions that are saved.
        found = still_open(project)
        doubtful = doubtful if found is None else found
    # The same time as ``endsAt``; for a song that is not in the queue, what a run would take.
    way = way_of(chosen, job.device if job else None, not project.has_sound, project.pictures)
    left = turn.ends - turn.starts if turn else queue.times.left(way, project.length, until)
    before = turn.before[-1].project if turn and turn.before else None
    return {
        "id": project.name,
        "title": info["title"],
        "url": info.get("url"),  # only for a song added from a link
        "source": info.get("source", SOUND),
        "pages": info.get("pages"),  # only for a sheet
        "pictures": len(info.get("pictures", ())),  # so many of these pages are read from their pixels
        "duration": project.duration,  # None for a sheet until its bars are read
        "size": folder_size(project.root),
        "mode": chosen.mode,
        "model": chosen.models,
        "auto": alone,
        "stages": [{"name": s.stage.name, "title": s.stage.title, "done": s.done} for s in steps],
        "ready": ready,
        "waiting": waiting,
        "confirmed": sorted(s.stage.checkpoint for s in steps if s.confirmed),
        "notes": counts.get("notes"),
        "doubtful": doubtful,
        "job": job.as_json() if job else None,
        # Only its owner may know the name of a song.
        "after": before.info["title"] if before and before.root.parent == project.root.parent else None,
        "before": len(turn.before) if turn else 0,
        # When it is expected to start, and to be ready or to stop at a question: seconds since 1970.
        "startsAt": round(time.time() + turn.starts) if turn else None,
        "endsAt": round(time.time() + turn.ends) if turn else None,
        "stopsAt": question,
        "secondsLeft": round(left),
        "runProgress": run_progress(job, left),
    }


def run_progress(job: Job | None, left: float) -> float | None:
    """How much of the time of the current run has passed."""
    if not job or job.state != "running":
        return None
    spent = job.spent()
    return round(spent / (spent + left), 4) if spent + left > 0 else 0.0


def first_line(project: Project) -> tuple[int, float, float]:
    """The page, top and bottom of the first line of a sheet: of the top of its first page until they are known."""
    try:
        first = with_surroundings(read_json(project.stage_dir("staves") / "staves.json"))[0]
    except (FileNotFoundError, IndexError):
        return 1, 0, UNREAD
    return first["page"], first["top"], first["bottom"]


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
        # In blocks: at once, a song of 20 minutes would take 600 MB.
        blocks = f.blocks(1 << 20, frames=last - first, dtype="int16", always_2d=True) if last > first else ()
        parts = [np.abs(b.astype(np.int32)).max(axis=1).astype(np.uint16) for b in blocks]
    if not parts:
        return (0.0,) * points
    loud = np.concatenate(parts)
    edges = np.linspace(0, len(loud), points, endpoint=False).astype(int)
    return tuple(np.round(np.maximum.reduceat(loud, edges) / 32768, 3).tolist())
