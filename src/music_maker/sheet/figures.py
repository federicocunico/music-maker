"""The numbers of tuplets as they are printed: figures of music or ordinary letters, and their brackets.

``tuplets`` finds out which notes each of them speaks of.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from .lines import Staff, carries_stems
from .notation import Notation
from .octaves import plain_eights
from .page import Page, Point
from .words import words_of

FIGURES = {f"timeSig{i}": i for i in range(10)}
# Signs that repeat bars, with a number over them.
REPEATS = ("repeat1Bar", "repeat2Bars")
# How far from its staff a number can be.
FAR = 16
# The figures of one number are this level. Those of a staff and of its tab may come nearly side by side.
LEVEL = 0.15
# The numbers in ordinary letters that can be those of tuplets.
TUPLETS = (3, 5, 6, 7, 9, 10, 11, 12, 13)
# A note is under a bracket when its middle is at most this far outside.
OUTSIDE = 0.8


@dataclass(eq=False)
class Number:
    count: int
    x0: float
    x1: float
    y: float
    bracket: tuple[float, float] | None = None
    span: tuple[float, float] = (0.0, 0.0)  # of the notes that it may speak of
    staves: list[tuple[float, Staff]] = field(default_factory=list)  # the nearest two, with their distance
    high: float = 0.0  # its figures
    signs: list[int] = field(default_factory=list)  # its figures, by their id, when they are signs of music

    @property
    def x(self) -> float:
        return (self.x0 + self.x1) / 2

    def reach(self, space: float) -> tuple[float, float]:
        """From where to where the notes under it stand."""
        left, right = self.bracket or (self.x - 0.7 * space, self.x + 0.7 * space)
        return left - OUTSIDE * space, right + OUTSIDE * space


def find_numbers(notation: Notation) -> list[Number]:
    """The numbers that are no time signature."""
    space = notation.space
    times = figures_of_times(notation)
    notation.used |= times
    times |= figures_of_repeats(notation)
    times |= {id(q) for *_, parts in plain_eights(notation.page, space) for q in parts}
    figures = [
        q
        for q in notation.page.symbols
        if q.name in FIGURES
        and id(q) not in times
        and any(s.top - FAR * space < q.y0 and q.y1 < s.bottom + FAR * space for s in notation.staves)
    ]
    found: list[Number] = []
    for q in sorted(figures, key=lambda q: (round((q.y0 + q.y1) / 2 / space), q.x0)):
        y, last = (q.y0 + q.y1) / 2, found[-1] if found else None
        if last and abs(y - last.y) < LEVEL * space and -0.1 * space <= q.x0 - last.x1 < 0.45 * space:
            last.count = last.count * 10 + FIGURES[q.name]
            last.x1 = q.x1
            last.signs.append(id(q))
        else:
            found.append(Number(FIGURES[q.name], q.x0, q.x1, y, high=q.y1 - q.y0, signs=[id(q)]))
    return found


def numbers_in_letters(notation: Notation) -> list[Number]:
    """Numbers written in ordinary letters, as many programs print those of tuplets. On a tab they are
    frets. A style that has other numbers as well is that of the fingers or of the bars."""
    space, found = notation.space, defaultdict(list)
    for word in words_of(notation.page):
        count = word.text.split(":")[0]
        near = [s for s in notation.staves if s.top - FAR * space < word.y < s.bottom + FAR * space]
        on_tab = any(s.kind == "tab" and s.away(word.y, word.y) < 0.5 for s in near)
        if count.isdecimal() and near and not on_tab and any(s.x0 < word.x < s.x1 for s in near):
            style = round(word.size, 1), word.italic, word.bold
            found[style].append(Number(int(count), word.x0, word.x1, word.y))
    kept = []
    for numbers in found.values():
        others = sum(n.count not in TUPLETS for n in numbers)
        if others <= 0.2 * len(numbers) and not counts_up([n.count for n in numbers]):
            kept += [n for n in numbers if n.count in TUPLETS]
    return kept


def counts_up(numbers: Sequence[int]) -> bool:
    """Is each number higher than the one before, as those of the bars are?"""
    return len(numbers) > 2 and all(a < b for a, b in pairwise(numbers))


def figures_of_times(notation: Notation) -> set[int]:
    """The figures of time signatures: two rows that meet in the middle of a staff."""
    found: set[int] = set()
    # A staff with one line may have its time too.
    places = [(s, notation.space_of(s), (s.top + s.bottom) / 2) for s in notation.staves]
    places += [(line, notation.space, line.y) for line in notation.singles]
    for staff, space, middle in places:
        tall = [
            q
            for q in notation.page.symbols
            if q.name in FIGURES
            and staff.x0 < q.x0 < staff.x1
            and q.y1 - q.y0 > 1.3 * space
            and middle - 6 * space < q.y0
            and q.y1 < middle + 6 * space
        ]
        over = [q for q in tall if abs(q.y1 - middle) < 0.5 * space]
        under = [q for q in tall if abs(q.y0 - middle) < 0.5 * space]
        for q in over:
            pair = [o for o in under if o.x0 < q.x1 + 0.5 * space and q.x0 < o.x1 + 0.5 * space]
            found |= {id(q), *map(id, pair)} if pair else set()
    return found


def figures_of_repeats(notation: Notation) -> set[int]:
    """The numbers over signs that repeat a bar, which count how often, and over rests of many bars."""
    space, signs = notation.space, notation.page.symbols
    middles = [((q.x0 + q.x1) / 2, q.y0) for q in signs if q.name.startswith(REPEATS)]
    ends = [[q for q in signs if q.name == f"restHBar{side}"] for side in ("Left", "Right")]
    middles += [((a.x0 + b.x1) / 2, a.y0) for a, b in zip(*ends, strict=False) if abs(a.y0 - b.y0) < space]
    middles += drawn_rests(notation)
    found = [
        q
        for q in signs
        if q.name in FIGURES
        and any(abs((q.x0 + q.x1) / 2 - x) < 1.6 * space and 0 < y - q.y1 < 5 * space for x, y in middles)
    ]
    notation.used |= {id(q) for q in found}
    return {id(q) for q in found}


def drawn_rests(notation: Notation) -> list[tuple[float, float]]:
    """The middle and the top of each thick bar on the middle line of a staff: a rest of many bars that is no
    sign of music."""
    found = []
    for block in notation.page.blocks:
        xs, ys = zip(*block.points, strict=True)
        for staff in notation.staves:
            space, middle = notation.space_of(staff), (staff.top + staff.bottom) / 2
            level = abs((min(ys) + max(ys)) / 2 - middle) < 0.4 * space and max(ys) - min(ys) < 1.2 * space
            wide = max(xs) - min(xs) > 3 * space
            if level and wide and not carries_stems(notation.page, block, space):
                found.append(((min(xs) + max(xs)) / 2, min(ys)))
    return found


def level_lines(page: Page, space: float) -> list[tuple[Point, Point]]:
    """What may be half of a bracket, from left to right."""
    lines = [((s.x0, s.y0), (s.x1, s.y1)) for s in page.slanted if s.x1 - s.x0 > 0.3 * space]
    return lines + [((f.x0, f.y), (f.x1, f.y)) for f in page.flats if f.x1 - f.x0 < 40 * space]


def bracket_of(
    number: Number, lines: Sequence[tuple[Point, Point]], space: float
) -> tuple[float, float] | None:
    """The two ends of the bracket that this number interrupts."""

    def level(end: Point) -> bool:
        return abs(end[1] - number.y) < 1.2 * space

    left = [a[0] for a, b in lines if -0.3 * space < number.x0 - b[0] < 1.8 * space and level(b)]
    right = [b[0] for a, b in lines if -0.3 * space < a[0] - number.x1 < 1.8 * space and level(a)]
    return (min(left), max(right)) if left and right else None
