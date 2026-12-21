"""Accuracy of one song's results against its references."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..project import Project
from .metrics import Result, score
from .notes import detected, generated, inside
from .reference import references
from .suggestions import Checked, check

HOW_TO = (
    "There is nothing to measure against yet. Mark bars you corrected as right with\n"
    '  music-maker reference SONG --bars 7-22 --tracks "Bass,Guitar"\n'
    "or import a correct tab with\n"
    "  music-maker reference SONG --import tab.gp\n"
    "or measure on songs whose notes are published: music-maker evaluate --dataset babyslakh"
)


@dataclass
class Measure:
    song: str
    # Before the bar grid: notes at the time they were heard.
    detected: Result
    # After it: notes where the tab writes them.
    written: Result
    references: int
    # Suggestions from repeated bars, each applied alone.
    suggestions: Checked = field(default_factory=Checked)


def measure(project: Project) -> Measure | None:
    """None when the song has no reference or no result."""
    found = references(project)
    if not found or not (project.stage_dir("arrange") / "score.json").exists():
        return None
    heard, tab = detected(project), generated(project)
    before, after = Result(), Result()
    for reference in found:
        start, end, tracks = reference["start"], reference["end"], reference["tracks"]
        for notes, total in ((heard, before), (tab, after)):
            here = inside(notes, start, end)
            mine = [n for n in here if tracks is None or n["track"] in tracks]
            others = [n for n in here if tracks is not None and n["track"] not in tracks]
            total.add(score(reference["notes"], mine, others))
    return Measure(project.name, before, after, len(found), check(project))
