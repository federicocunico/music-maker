"""Notes as the metrics see them, from the pipeline's results and from tabs.

Two moments are measured apart, so that the two sources of error stay separate:
- detected: the accepted notes at the time the models heard them, before the
  bar grid is applied;
- written: the notes of the tab, placed back in the recording by the bar lines.
"""

from __future__ import annotations

import numpy as np

from ..grid import grid_from_json
from ..pipeline import Decisions
from ..project import Project
from ..quantize import TICKS
from ..stages.arrange import played_hits
from ..stages.consensus import DRUM_PITCHES, family_of
from ..stages.parts import apply_operations, removed_parts
from ..storage import read_json
from .metrics import CLASSES, DRUM_FAMILIES, class_of_program

# A drum hit has no length; this one only keeps mir_eval happy.
HIT = 0.05


def parts_decision(project: Project) -> dict:
    """The parts answer in use: the user's, or the proposal an automatic run accepted."""
    return (
        Decisions(project).all().get("parts")
        or read_json(project.stage_dir("parts") / "proposal.json")["value"]
    )


def drum_pitch(piece: str) -> int:
    return DRUM_FAMILIES[family_of("toms" if piece.startswith("tom") else piece)]


def detected(project: Project) -> list[dict]:
    """Accepted notes and played drum hits, at the time they were heard."""
    data = read_json(project.stage_dir("consensus") / "notes.json")
    grid = grid_from_json(read_json(project.stage_dir("grid") / "grid.json"))
    decision = parts_decision(project)
    owner = apply_operations(
        data["notes"],
        read_json(project.stage_dir("parts") / "assignment.json"),
        decision.get("operations", []),
    )
    gone = removed_parts(decision.get("operations", []))
    kinds = {p["id"]: p["kind"] for p in decision["parts"] if p["id"] not in gone}
    notes = [
        {"onset": n["onset"], "offset": n["offset"], "pitch": n["pitch"], "track": CLASSES[kinds[owner[i]]]}
        for i, n in enumerate(data["notes"])
        if n["accepted"] and owner[i] in kinds
    ]
    if "drums" in kinds.values():
        notes += [
            {
                "onset": h["onset"],
                "offset": h["onset"] + HIT,
                "pitch": drum_pitch(h["piece"]),
                "track": "drums",
            }
            for h in played_hits(data["drums"], grid)
        ]
    return sorted(notes, key=lambda n: (n["onset"], n["pitch"]))


def bar_seconds(bar_times: list[float], bars: int) -> list[float]:
    """Start of each bar and the end of the last, extended when the tab has more bars."""
    times = list(bar_times[: bars + 1])
    step = bar_times[-1] - bar_times[-2]
    while len(times) <= bars:
        times.append(times[-1] + step)
    return times


def written(score: dict, bar_times: list[float], classes: list[str] | None = None) -> list[dict]:
    """The notes of a tab, placed in the recording by the bar lines.

    ``score`` is the pipeline's score.json or a tab read back from Guitar Pro.
    A position inside a bar is the same share of the bar in the recording, so a
    bar whose time signature was changed by hand still lines up.
    """
    tracks = score["tracks"]
    bars = max((len(t["bars"]) for t in tracks), default=0)
    times = bar_seconds(bar_times, bars)
    lengths = score.get("bar_ticks") or [score["beats_per_bar"] * TICKS] * bars
    notes = []
    for index, track in enumerate(tracks):
        name = (
            classes[index]
            if classes
            else CLASSES.get(track.get("kind", ""))
            or class_of_program(track.get("program", 0), track.get("percussion", False))
        )
        for number, bar in enumerate(track["bars"]):
            start, size = times[number], (times[number + 1] - times[number]) / lengths[number]
            for beat in bar:
                onset = start + beat["start"] * size
                offset = onset + beat["ticks"] * size
                for note in beat["notes"]:
                    if note.get("tie"):
                        continue
                    if track.get("percussion"):
                        piece = DRUM_PITCHES.get(note["percussion"])
                        if piece is None:
                            continue
                        notes.append(
                            {
                                "onset": onset,
                                "offset": onset + HIT,
                                "pitch": drum_pitch(piece),
                                "track": "drums",
                            }
                        )
                    else:
                        notes.append(
                            {"onset": onset, "offset": offset, "pitch": note["pitch"], "track": name}
                        )
    return sorted(notes, key=lambda n: (n["onset"], n["pitch"]))


def generated(project: Project) -> list[dict]:
    score = read_json(project.stage_dir("arrange") / "score.json")
    return written(score, score["bar_times"])


def inside(notes: list[dict], start: float, end: float, tracks: list[str] | None = None) -> list[dict]:
    """Notes that start in a stretch of time, on some tracks only when given."""
    onsets = np.array([n["onset"] for n in notes])
    return [
        n
        for n, t in zip(notes, onsets, strict=True)
        if start - 1e-6 <= t < end and (tracks is None or n["track"] in tracks)
    ]
