"""Staves drawn by hand, and what the invented sheets of ``tests/sheets`` are known to hold.

``Paper`` draws a page as the reader of a PDF would give it. ``in_one_form`` puts a bar in one form,
whether it was read or is known, so that a test can compare the two.
"""

from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from music_maker.sheet import staves, written
from music_maker.sheet.drums import SOUNDS
from music_maker.sheet.notes import rows_of
from music_maker.sheet.page import Block, Curve, Flat, Letter, Page, Symbol, Upright
from music_maker.sheet.reading import BarNotes, Row, Space
from music_maker.sheet.vector import read_pdf

SHEETS = Path(__file__).parent / "sheets"
DRAWN = sorted((SHEETS / "drawn").glob("*.pdf"))
SPACE = 6.0
LEFT, RIGHT = 60.0, 540.0
# These sound different and are drawn alike: a sheet cannot tell them apart.
DRAWN_ALIKE = {39: 38, 40: 38, 41: 45, 59: 126, 93: 51}
PLACES = {drum: where for where, (drum, _) in SOUNDS.items()}
CROSSES = {"heavy x", "heavy x hat"}  # one of the two engravers has only the ordinary cross
HIGHER = {"guitar", "bass"}


# --- the invented sheets ---------------------------------------------------------------


@lru_cache(maxsize=2)
def pages_and_staves(path: Path) -> tuple[list[Page], dict]:
    pages = list(read_pdf(path))
    return pages, staves.find(pages)[0]


def read(path: Path) -> dict[str, tuple[written.State, list[BarNotes | None]]]:
    """Every staff of notes or drums of a sheet: what is remembered at its end, and its bars."""
    pages, found = pages_and_staves(path)
    bars = {s["id"]: [None] * len(found["bars"]) for s in found["staves"] if s["kind"] != "tab"}
    states = {name: written.State() for name in bars}
    for system in range(len(found["systems"])):
        for row in rows_of(pages, found, system):
            if row.staff["kind"] != "tab":
                name = row.staff["id"]
                for space, bar in zip(row.bars, written.read_row(row, states[name]), strict=True):
                    bars[name][space.index] = bar
    return {name: (states[name], bars[name]) for name in bars}


def content(path: Path) -> dict:
    return json.loads(path.with_suffix(".json").read_text())


def known(path: Path) -> list[dict]:
    """The staves of notes that a sheet holds, from the top: kind, and bars as voices of beats."""
    piece = json.loads((SHEETS / f"{content(path)['piece']}.json").read_text())
    found = []
    for track in piece["tracks"]:
        for staff in filter(None, (track, track.get("lower"))):
            voices = [staff["bars"], *staff.get("voices", [])]
            bars = [[voice[i] for voice in voices] for i in range(len(staff["bars"]))]
            found.append({"kind": track["kind"], "bars": bars})
    return found


def in_one_form(voices: list[list[dict]], higher: int = 0, crosses_alike: bool = False) -> list[tuple]:
    """The beats of a bar in order. A whole note has no stem, so in which voice it is cannot be seen."""
    beats: dict[tuple, list] = defaultdict(list)
    two = sum(bool(voice) for voice in voices) > 1
    for number, voice in enumerate(voices, 1):
        for beat in voice:
            seen = 0 if beat["value"] == 1 or not two else number
            length = (round(beat["start"], 3), beat["value"], beat["dots"], beat["tuplet"])
            key = (*length, beat.get("grace", False), seen, not beat["notes"])
            beats[key] += [sound(note, higher, crosses_alike) for note in beat["notes"]]
    return sorted((*key, tuple(sorted(notes))) for key, notes in beats.items())


def sound(note: dict, higher: int, crosses_alike: bool) -> tuple:
    if "drum" in note:
        place, shape = PLACES[DRAWN_ALIKE.get(note["drum"], note["drum"])]
        return place, "x" if crosses_alike and shape in CROSSES else shape
    if "place" in note:
        return note["place"], note["shape"]
    return (0, False) if note.get("dead") else (note["pitch"] + higher, note["tie"])


def written_higher(state: written.State, kind: str) -> int:
    """How much higher a staff is written than it sounds."""
    clef = state.pitches.clef
    return 12 if kind in HIGHER and clef and not clef.octave else 0


# --- pages made by hand ------------------------------------------------------------------


class Paper:
    """A page to draw on. ``x`` is in points, and a place counts the lines and spaces from the last line."""

    def __init__(self, space: float = SPACE):
        self.space = space
        self.page = Page(1, 600, 850)

    def staff(self, top: float, clef: str = "gClef", lines: int = 5) -> tuple[float, ...]:
        places = tuple(top + i * self.space for i in range(lines))
        self.page.flats += [Flat(y, LEFT, RIGHT, 0.1 * self.space) for y in places]
        line = {"gClef": 2, "fClef": 6, "unpitchedPercussionClef1": 4}[clef.removesuffix("8vb")]
        self.sign(clef, LEFT + self.space, self.at(places, line), 2.5, 5)
        return places

    def at(self, lines: tuple[float, ...], place: int) -> float:
        return lines[-1] - place * self.space / 2

    def sign(self, name: str, x: float, y: float, wide: float = 1.2, high: float = 1.0, size=1.0) -> None:
        """A sign whose middle is here."""
        w, h = wide * self.space * size / 2, high * self.space * size / 2
        self.page.symbols.append(Symbol(name, x - w, y - h, x + w, y + h, y, size, 1.0))

    def head(self, lines: tuple[float, ...], place: int, x: float, name: str = "noteheadBlack") -> float:
        """A head with its ledger lines. Returns its height."""
        y = self.at(lines, place)
        self.sign(name, x, y)
        for line in [*range(-2, place - 1, -2), *range(10, place + 1, 2)]:
            wide = 0.9 * self.space
            self.page.flats.append(Flat(self.at(lines, line), x - wide, x + wide, 0.1 * self.space))
        return y

    def note(
        self,
        lines: tuple[float, ...],
        places: int | tuple[int, ...],
        x: float,
        up: bool = True,
        flags: int = 0,
        name: str = "noteheadBlack",
    ) -> None:
        """A chord on one stem, 3.5 spaces long."""
        ys = [self.head(lines, p, x, name) for p in ([places] if isinstance(places, int) else places)]
        end = min(ys) - 3.5 * self.space if up else max(ys) + 3.5 * self.space
        self.stem(x, (max(ys) if up else min(ys)), end)
        if flags:
            flag = {1: "flag8th", 2: "flag16th", 3: "flag32nd"}[flags] + ("Up" if up else "Down")
            at = x + (1.1 if up else -0.1) * self.space
            self.sign(flag, at, end + (1.4 if up else -1.4) * self.space, 1.0, 3)

    def stem(self, x: float, start: float, end: float) -> None:
        """From a head at this place to its free end: on the right of the head when it goes up."""
        at = x + (0.55 if end < start else -0.55) * self.space
        self.page.uprights.append(Upright(at, min(start, end), max(start, end), 0.12 * self.space))

    def beam(self, x0: float, x1: float, y: float) -> None:
        half = 0.25 * self.space
        self.page.blocks.append(Block(((x0, y - half), (x1, y - half), (x1, y + half), (x0, y + half))))

    def rest(self, lines: tuple[float, ...], x: float, value: int = 4, place: int = 4) -> None:
        name = {1: "restWhole", 2: "restHalf", 4: "restQuarter"}.get(value, f"rest{value}th")
        self.sign(name, x, self.at(lines, place), 1.0, 2.5 if value > 2 else 0.5)

    def tie(self, x0: float, x1: float, y: float, over: bool = True) -> None:
        high = -self.space if over else self.space
        points = tuple((x0 + (x1 - x0) * i / 8, y + high * i * (8 - i) / 16) for i in range(9))
        self.page.curves.append(Curve(points, True))

    def write(self, text: str, x: float, base: float, size: float = 1.4) -> float:
        """A text, each letter half as wide as it is high. Returns where it ends."""
        high = size * self.space
        for letter in text:
            self.page.letters.append(
                Letter(letter, x, base - 0.7 * high, x + 0.5 * high, base, base, high, "Any")
            )
            x += 0.5 * high
        return x

    def dashes(self, x0: float, x1: float, y: float, hook: float = 0.0) -> None:
        """A dashed line, and a hook at its end that goes this many spaces down, or up when negative."""
        at = x0
        while at < x1:
            end = min(at + self.space, x1)
            self.page.flats.append(Flat(y, at, end, 0.1 * self.space))
            at += 1.6 * self.space
        if hook:
            top, bottom = sorted((y, y + hook * self.space))
            self.page.uprights.append(Upright(end, top, bottom, 0.1 * self.space))

    def row(
        self,
        lines: tuple[float, ...],
        bars: list[tuple[float, float]] | None = None,
        time: tuple[int, int] = (4, 4),
        kind: str = "staff",
        name: str = "s1",
        first: int = 0,
    ) -> Row:
        """The staff as the reader of notes gets it. Its bars get their lines here."""
        ends = bars or [(LEFT + 6 * self.space, RIGHT)]
        for _, end in ends:
            self.page.uprights.append(Upright(end, lines[0], lines[-1], 0.15 * self.space))
        spaces = tuple(Space(first + i, x0, x1, time) for i, (x0, x1) in enumerate(ends))
        around = 8 * self.space
        return Row(
            self.page,
            {"id": name, "kind": kind},
            lines,
            LEFT,
            RIGHT,
            spaces,
            lines[0] - around,
            lines[-1] + around,
        )


def lengths(bar: BarNotes) -> list[list[tuple]]:
    """Of each voice: start in quarters, value with its dots, and tuplet."""
    return [
        [(b["start"] / 12, b["value"] + 0.1 * b["dots"], b["tuplet"]) for b in voice] for voice in bar.voices
    ]


def pitches(bar: BarNotes) -> list[list[list[int]]]:
    return [[[n["pitch"] for n in b["notes"]] for b in voice] for voice in bar.voices]
