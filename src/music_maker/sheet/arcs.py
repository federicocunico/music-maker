"""Find the arcs of a page, and what each joins on a tab: a note held over, or two frets.

``unit`` is the space of the staves of the sheet, which signs are as large as, also around a tab.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from .numbers import Number, is_ring
from .page import Curve, Page
from .reading import Row

# An arc is at least this long, and its ends are nearly on one height: a bend climbs.
SHORTEST = 0.9
STEEPEST = 0.35
# How well both ends of an arc must fit the height of a line, in spaces of the tab.
FITS = 0.35


@dataclass(frozen=True)
class Arc:
    x0: float
    y0: float
    x1: float
    y1: float
    over: bool  # does it bend upwards, over what it joins?
    curve: Curve


@dataclass(eq=False)
class Joined:
    """An arc on a tab: its string, and the numbers at its ends, None where none is printed."""

    arc: Arc
    string: int
    first: Number | None
    last: Number | None


def arcs_of(page: Page, unit: float) -> list[Arc]:
    """The thin arcs of a page that lie level or nearly so."""
    found = []
    for curve in page.curves:
        left, right = min(curve.points), max(curve.points)
        wide = right[0] - left[0]
        if is_ring(curve):
            continue
        if wide < SHORTEST * unit or abs(left[1] - right[1]) > STEEPEST * wide + 0.5 * unit:
            continue
        middle = sum(y for _, y in curve.points) / len(curve.points)
        found.append(Arc(*left, *right, middle < (left[1] + right[1]) / 2, curve))
    return sorted(found, key=lambda a: (a.x0, a.x1, a.y0))


def on_tab(row: Row, arcs: Iterable[Arc], numbers: Sequence[Number], unit: float) -> Iterator[Joined]:
    """The arcs that belong to the lines of a tab."""
    top, space = row.lines[0], row.space
    size = max((n.size for n in numbers), default=space)
    lines: dict[int, list[Number]] = {s: [] for s in range(len(row.lines))}
    for number in numbers:
        lines[number.string].append(number)
    for arc in arcs:
        places = [(y - top) / space for y in (arc.y0, arc.y1)]
        level = any(-1.2 < y < len(row.lines) + 0.2 for y in places)
        if arc.x1 < row.x0 or arc.x0 > row.x1 or not level:
            continue
        fits = [fit(row, arc, places, string, on_line, size, unit) for string, on_line in lines.items()]
        off, joined = min(fits, key=lambda f: f[0])
        if off < FITS:
            yield joined


def fit(
    row: Row,
    arc: Arc,
    places: Sequence[float],
    string: int,
    numbers: Sequence[Number],
    size: float,
    unit: float,
) -> tuple[float, Joined]:
    """How far an arc is from joining the numbers of one string, and which these would be."""
    line = len(row.lines) - 1 - string
    first = before(numbers, arc.x0, unit)
    last = next((n for n in numbers if n.x0 - 1.2 * unit <= arc.x1 <= n.x + n.size and n is not first), None)
    # Over or under a figure the arc keeps clear of it in most programs; where no number is, it may end on
    # the line.
    clear = 0.5 * size / row.space * (1 if arc.over else -1)
    off = []
    for y, number in zip(places, (first, last), strict=True):
        beside = abs(y + clear - line)
        off.append(min(beside, abs(y - line) + 0.1) if number else min(abs(y - line), beside + 0.25))
    cut = (arc.x0 < row.x0 + 3 * unit and not first) or (arc.x1 > row.x1 - 2 * unit and not last)
    return (min(off) if cut else sum(off) / 2), Joined(arc, string, first, last)


def before(numbers: Sequence[Number], x: float, unit: float) -> Number | None:
    """The number an arc begins at: right over it, or a little before."""
    for reach in (0.6, 1.2):
        for number in reversed(numbers):
            if number.x - reach * number.size <= x <= number.right + unit:
                return number
    return None
