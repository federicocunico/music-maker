"""How often the suggestions from repeated bars are right, on songs with references."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..project import Project
from ..quantize import TICKS
from ..refine import repetition
from ..storage import read_json
from .metrics import CLASSES, TOLERANCE
from .notes import bar_seconds
from .reference import references

# A note written in another part, a missing note, a different note.
KINDS = ("move", "add", "change")


@dataclass
class Checked:
    """Suggestions of each kind: how many there were, and how many were right."""

    right: Counter = field(default_factory=Counter)
    total: Counter = field(default_factory=Counter)

    def add(self, other: Checked) -> None:
        self.right.update(other.right)
        self.total.update(other.total)

    def as_json(self) -> dict:
        return {k: {"right": self.right[k], "of": self.total[k]} for k in KINDS}


def kind_of(suggestion: dict) -> str:
    if suggestion["was"] is not None:
        return "change"
    return "move" if suggestion["elsewhere"] else "add"


def check(project: Project) -> Checked:
    """A suggestion is right when its instrument really plays the note there, and
    does not play the note it replaces."""
    found = Checked()
    covered = references(project)
    score_file = project.stage_dir("arrange") / "score.json"
    if not covered or not score_file.exists():
        return found
    score = read_json(score_file)
    times = bar_seconds(score["bar_times"], max(len(t["bars"]) for t in score["tracks"]))
    lengths = score.get("bar_ticks") or [score["beats_per_bar"] * TICKS] * (len(times) - 1)
    classes = {t["id"]: CLASSES.get(t.get("kind", "")) for t in score["tracks"]}
    for suggestion in repetition.for_score(score):
        name = classes[suggestion["track"]]
        bar = suggestion["bar"]
        onset = times[bar] + suggestion["slot"] * 3 * (times[bar + 1] - times[bar]) / lengths[bar]
        for r in covered:
            if r["start"] <= onset < r["end"] and (r["tracks"] is None or name in r["tracks"]):
                played = {
                    n["pitch"]
                    for n in r["notes"]
                    if n["track"] == name and abs(n["onset"] - onset) <= TOLERANCE
                }
                kind = kind_of(suggestion)
                found.total[kind] += 1
                found.right[kind] += suggestion["pitch"] in played and suggestion["was"] not in played
                break
    return found
