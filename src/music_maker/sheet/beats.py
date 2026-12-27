"""What is played at one moment in one track, as the playing signs see it.

A sign stands over a beat of the staff, over a number of the tab, or between the two, and it holds
for both. So the beats of a staff and of the tab under it are put together here, and a sign is
written on the entries of both.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from .arcs import Joined
from .drums import SOUNDS, Sounds
from .notation import Notation
from .numbers import Number
from .page import Page
from .reading import BarNotes, Row

# A beat of the staff and a column of the tab are one when they are this near, in spaces of the staves.
SAME, BESIDE = 1.0, 0.35
# Half the width of a beat whose numbers are not known.
HALF = 0.6
# How far over a track its signs may stand when nothing else is there.
ROOM = 16


@dataclass(eq=False)
class Beat:
    bar: int  # in the row
    x: float
    x0: float
    x1: float
    numbers: list[Number] = field(default_factory=list)
    entries: list[dict] = field(default_factory=list)  # of the staff and of the tab, in notes.json
    small: bool = False

    @property
    def notes(self) -> list[dict]:
        return [note for entry in self.entries for note in entry["notes"]]

    def sign(self, name: str, value: object = True) -> None:
        """A sign of the beat itself, such as a stroke of the hand."""
        for entry in self.entries:
            entry[name] = value

    def sign_notes(self, name: str, value: object = True) -> None:
        for note in self.notes:
            note[name] = value


@dataclass(eq=False)
class Group:
    """The rows of one system that share their signs: a staff, a tab, or a staff over its tab."""

    page: Page
    staff: Row | None
    tab: Row | None
    unit: float  # the space of the staves, which signs are drawn for
    above: float  # where what is over these rows ends
    below: float  # where what is under them begins
    notation: Notation | None = None
    beats: list[Beat] = field(default_factory=list)
    numbers: Sequence[Number] = ()
    taken: set[int] = field(default_factory=set)  # what has been understood, by its id
    doubts: list[tuple[float, str]] = field(default_factory=list)  # where, and what is not understood
    tab_bars: Sequence[BarNotes] = ()
    joined: Sequence[Joined] = ()  # the arcs of the tab
    sounds: Sounds = field(default_factory=lambda: SOUNDS)  # what the heads of drums stand for on this sheet

    @property
    def row(self) -> Row:
        row = self.tab or self.staff
        assert row
        return row

    @property
    def zones(self) -> list[tuple[float, float]]:
        """Where words and signs over the beats can stand, the nearest to the tab first."""
        top = max(self.above, self.rows[0].lines[0] - ROOM * self.unit)
        zones = [(top, self.rows[0].lines[0])]
        if self.staff and self.tab:
            zones.insert(0, (self.staff.lines[-1], self.tab.lines[0]))
        return zones

    @property
    def rows(self) -> list[Row]:
        return [row for row in (self.staff, self.tab) if row]

    def nearest(self, x: float) -> Beat | None:
        return min(self.beats, key=lambda b: abs(b.x - x), default=None)

    def beat_of(self, number: Number) -> Beat:
        return next(b for b in self.beats if number in b.numbers)

    def on_string(self, string: int) -> list[Number]:
        return [n for n in self.numbers if n.string == string]

    def held_note(self, beat: Beat, string: int, fret: int) -> dict:
        """The note of a beat that goes on without a number, put on the tab if it is not there yet."""
        assert self.tab
        entry = next((e for e in beat.entries if any("string" in n for n in e["notes"])), None)
        note = next((n for n in entry["notes"] if n.get("string") == string), None) if entry else None
        if note:
            return note
        note = {"string": string, "fret": fret, "tie": True}
        if entry is None:
            shape = {"value": 4, "dots": 0, "tuplet": 0, "start": 0, "ticks": 0}
            entry = {**shape, "x": round(beat.x, 2), "notes": []}
            beat.entries.append(entry)
            voice = self.tab_bars[beat.bar].voices[0]
            voice.append(entry)
            voice.sort(key=lambda e: e["x"])
        entry["notes"].append(note)
        return note


def beats_of(
    staff: Sequence[BarNotes], tab: Sequence[BarNotes], numbers: Iterable[Number], unit: float
) -> list[Beat]:
    """The beats of a track in one system, from the left. Rests are left out."""
    by_note = {id(n.note): n for n in numbers}
    beats = []
    for bar, entry in entries_of(tab):
        own = [by_note[id(n)] for n in entry["notes"] if id(n) in by_note]
        x0 = min((n.x0 for n in own), default=entry["x"] - HALF * unit)
        x1 = max((n.x1 for n in own), default=entry["x"] + HALF * unit)
        beats.append(Beat(bar, entry["x"], x0, x1, own, [entry], bool(entry.get("grace"))))
    on_tab = list(beats)
    for bar, entry in entries_of(staff):
        x, small = entry["x"], bool(entry.get("grace"))
        same = [b for b in on_tab if b.small == small and is_at(b, x, unit)]
        if same:
            min(same, key=lambda b: abs(b.x - x)).entries.append(entry)
        else:
            beats.append(Beat(bar, x, x - HALF * unit, x + HALF * unit, [], [entry], small))
    return sorted(beats, key=lambda b: b.x)


def is_at(beat: Beat, x: float, unit: float) -> bool:
    return abs(beat.x - x) < SAME * unit or beat.x0 - BESIDE * unit < x < beat.x1 + BESIDE * unit


def entries_of(bars: Iterable[BarNotes]) -> Iterator[tuple[int, dict]]:
    for i, bar in enumerate(bars):
        for voice in bar.voices:
            for entry in voice:
                if entry["notes"]:
                    yield i, entry
