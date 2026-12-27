"""Signs that repeat what was played before: one bar, written as a stroke between two dots, or two bars.

    same_again(groups, found)      writes the bars again, in every staff of the track, and returns the doubts

A tab file has no such sign, so the notes are written out. What was doubtful in the bar that is repeated is so
in the new one too.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from copy import deepcopy
from dataclasses import dataclass

from .beats import Group
from .notation import bar_at
from .page import Symbol
from .reading import Row, Space

ONE, TWO = "repeat1Bar", "repeat2Bars"
# A sign for two bars stands this near to the bar line between them, in spaces.
AT_LINE = 1.5
NOTHING = "This sign repeats the bar before, and there is none that it could repeat."

# A bar of a staff, by its id and its place in the sheet, and the bar whose notes it got.
Copies = dict[tuple[str, int], int]
Places = dict[tuple[str, int], tuple[float, float]]


def same_again(groups: Sequence[Group], found: dict[str, list], times: Sequence[tuple[int, int]]) -> Copies:
    """Fill every bar that has such a sign. ``times`` are those of all bars."""
    copies: Copies = {}
    places: Places = {
        (row.staff["id"], bar.index): (bar.x0, bar.x1) for g in groups for row in g.rows for bar in row.bars
    }
    for wanted in sorted(wanted_in(groups, found), key=lambda w: w.index):
        source, index = wanted.source, wanted.index
        if source < 0 or not found[wanted.staff][source] or times[source] != times[index]:
            wanted.group.doubts.append((wanted.x, NOTHING))
            continue
        # The tab under a staff, or the other hand of a piano, may leave its own sign out.
        others = [own for own in same_track(groups, wanted) if (own, index) not in copies]
        for own in (wanted.staff, *(own for own in others if is_blank(found[own][index]))):
            found[own][index] = moved(found[own][source], places, (own, source), (own, index))
            copies[own, index] = source
    return copies


@dataclass(frozen=True)
class Wanted:
    """A bar that repeats another one, which is -1 when there is none."""

    index: int
    source: int
    staff: str
    x: float
    group: Group


def wanted_in(groups: Sequence[Group], found: dict[str, list]) -> Iterator[Wanted]:
    for group in groups:
        for row in group.rows:
            for sign in group.page.symbols:
                if sign.name in (ONE, TWO) and is_on(row, sign):
                    group.taken.add(id(sign))
                    for bar, source in repeated(row, sign, found):
                        yield Wanted(bar.index, source, row.staff["id"], sign.x0, group)


def same_track(groups: Sequence[Group], wanted: Wanted) -> list[str]:
    """The other staves that show the same bar and are played by the same hands."""
    name = wanted.group.rows[0].staff["name"]
    return [
        row.staff["id"]
        for group in groups
        for row in group.rows
        if (group is wanted.group or (name and row.staff["name"] == name))
        and row.staff["id"] != wanted.staff
        and any(bar.index == wanted.index for bar in row.bars)
    ]


def is_on(row: Row, sign: Symbol) -> bool:
    y = (sign.y0 + sign.y1) / 2
    return row.lines[0] < y < row.lines[-1] and row.x0 < sign.x0 < row.x1


def repeated(row: Row, sign: Symbol, found: dict[str, list]) -> list[tuple[Space, int]]:
    """The bars that a sign fills, each with the one it repeats."""
    x = (sign.x0 + sign.x1) / 2
    at = bar_at(row, x)
    if at < 0:
        return []
    bar = row.bars[at]
    if sign.name == ONE:
        return [(bar, bar.index - 1)]
    near = [i for i in range(1, len(row.bars)) if abs(row.bars[i].x0 - x) < AT_LINE * row.space]
    first = near[0] - 1 if near else at  # some programs put it in the first of the two
    both = [b for b in row.bars[first : first + 2] if is_blank(found[row.staff["id"]][b.index])]
    return [(b, b.index - 2) for b in both] or [(bar, -1)]


def is_blank(bar: dict | None) -> bool:
    """Is neither a note nor a rest printed in this bar?"""
    return bar is not None and not any("x" in beat for voice in bar["voices"] for beat in voice)


def moved(bar: dict, places: Places, source: tuple[str, int], target: tuple[str, int]) -> dict:
    """The same bar once more, at its own place on the page."""
    again = deepcopy(bar)
    x0, x1 = places[target]
    left, right = places.get(source, (x0, x1))
    for voice in again["voices"]:
        for beat in voice:
            if "x" in beat:
                beat["x"] = round(x0 + (beat["x"] - left) * (x1 - x0) / (right - left), 2)
            if beat["start"] == 0:
                for note in beat["notes"]:
                    note["tie"] = False  # what it was held over from is not played before this one
    return again


def doubts_again(doubts: Sequence[dict], copies: Copies) -> list[dict]:
    """What is doubtful in a bar that was repeated, for the bars that repeat it."""
    known = list(doubts)
    for (staff, index), source in sorted(copies.items(), key=lambda c: c[0][1]):
        known += [{**d, "bar": index} for d in known if d["staff"] == staff and d["bar"] == source]
    return known[len(doubts) :]
