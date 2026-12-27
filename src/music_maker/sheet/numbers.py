"""Find the numbers of a tab: which string, which fret, and which of them are played together.

Distances are in the size of the figures, or in the space between two lines of the tab.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace

from .page import Curve, Symbol
from .reading import Row
from .rhythm import Column
from .shapes import Box, box, distance

# How far the middle of a number may be from its line, and what is written over or under the lines.
ON_LINE = 0.3
# Half the height of a figure, for a letter such as x that is lower than a figure but stands on its foot.
HALF_FIGURE = 0.358
# Smallest and largest figures, in spaces of the tab.
SMALLEST, LARGEST = 0.5, 1.9
# Two figures of one number nearly touch. Larger holes part two numbers.
TOUCHING, OVERLAP = 0.13, 0.1
SAME_SIZE = 0.1
# A grace note is written smaller than the others, and what is larger is a time or no number of the tab.
SMALL, LARGER = 0.9, 1.15
# So many of the numbers have to stand as far over the lines as the others, if they do not stand on them.
ALIKE = 0.8
# Numbers of one column have their middles this near to each other.
ONE_COLUMN = 0.75
HIGHEST_FRET = 40
# How far behind a number the small one in brackets can be that belongs to it.
BEHIND = 2.2

NUMBER = re.compile(r"([(\[<{]?)(?:(\d{1,2})(?:\.(\d))?|([xX×✕]))([)\]>}]?)")
CLOSES = {"(": ")", "[": "]", "<": ">", "{": "}"}
LETTERS = set("0123456789.xX×✕()[]<>{}")


@dataclass(frozen=True)
class Figure:
    """One letter of a number. Some programs draw them as signs of music."""

    text: str
    x0: float
    x1: float
    foot: float
    middle: float
    size: float


@dataclass(eq=False)
class Number:
    string: int  # from the lowest, starting at 0
    fret: int  # 0 for a dead note
    dead: bool
    x: float  # the middle of its figures, without brackets
    x0: float
    x1: float
    y: float  # the line it stands on
    size: float
    bracket: str = ""  # "(" is a ghost note or one held over, "<" a harmonic
    tenth: int = 0  # 2 for the harmonic at fret 3.2
    small: bool = False
    ring: bool = False  # it is in a circle, as some programs write a half or a whole
    behind: Number | None = None  # a small number in brackets that belongs to this one
    note: dict = field(default_factory=dict)  # as notes.json has it; the signs are added to it later

    def __post_init__(self) -> None:
        self.note |= {"string": self.string, "fret": self.fret, "tie": False}
        if self.dead:
            self.note["dead"] = True

    @property
    def right(self) -> float:
        """Where it ends, with what belongs to it."""
        return self.behind.x1 if self.behind else self.x1


@dataclass(frozen=True)
class Style:
    """How a sheet writes the numbers of one tab, which is the same in all its rows."""

    size: float  # of nearly all of them, in spaces of the tab
    over: float = 0.0  # how far over their lines they stand, in spaces; most sheets write them on the lines


def style_of(rows: Iterable[Row]) -> Style:
    """What most numbers of these rows agree on."""
    over, sizes = Counter(), Counter()
    for row in rows:
        figures = [f for f in figures_of(row) if f.text.isdigit()]
        between = any(row.lines[0] < f.middle < row.lines[-1] for f in figures)
        for figure in figures if between else ():
            away = min(row.lines, key=lambda y: abs(y - figure.middle)) - figure.middle
            # Half way between two lines a number belongs to the line that it stands on.
            over[round((away / row.space) % 1 if abs(away) > ON_LINE * row.space else 0, 1)] += 1
            sizes[round(figure.size / row.space, 2)] += 1
    if not sizes:
        return Style(1.0)
    shares = {at: sum(n for a, n in over.items() if abs(a - at) < 0.15) for at in over}
    best = max(shares, key=lambda at: (shares[at], over[at]))
    if shares[best] < ALIKE * over.total():
        best = 0.0
    size = max(sizes, key=lambda s: (sum(n for z, n in sizes.items() if abs(z / s - 1) < 0.04), s))
    return Style(size, best)


def numbers_of(row: Row, style: Style | None = None) -> list[Number]:
    """The numbers on the lines of a tab, from the left."""
    style = style or style_of([row])
    found = []
    figures = figures_of(row, style.over)
    if style.over:
        figures = [
            replace(f, foot=f.foot + style.over * row.space, middle=f.middle + style.over * row.space)
            for f in figures
        ]
    for string, line in enumerate(reversed(row.lines)):
        for group in groups_on(on_line(figures, line, row.space)):
            found += [number_of(part, string, line) for part in parted(group)]
    usual = style.size * row.space
    found = [n for n in found if n and n.size < LARGER * usual]
    for number in found if style.over else ():
        number.y -= style.over * row.space
    rings = list(rings_of(row))
    for number in found:
        number.small = number.size < SMALL * usual
        number.ring = any(is_around(ring, number) for ring in rings)
    found.sort(key=lambda n: (n.x, n.string))
    return [n for n in found if not (n.small and n.bracket and belongs(n, found, usual))]


def rings_of(row: Row) -> Iterator[Box]:
    """The circles on a tab, drawn with a pen or as signs. One around a chord is higher than wide."""
    for curve in row.page.curves:
        x0, y0, x1, y1 = box(curve.points)
        if is_ring(curve):
            yield x0, y0, x1, y1
    for sign in (*row.page.unknown, *row.page.symbols):
        yield sign.x0, sign.y0, sign.x1, sign.y1


def is_ring(curve: Curve) -> bool:
    """Does this stroke of a pen end where it began?"""
    x0, y0, x1, y1 = box(curve.points)
    return not curve.filled and distance(curve.points[0], curve.points[-1]) < 0.3 * (x1 - x0 + y1 - y0)


def is_around(ring: Box, number: Number) -> bool:
    x0, y0, x1, y1 = ring
    half = HALF_FIGURE * number.size
    inside = x0 < number.x0 and number.x1 < x1 and y0 < number.y - half and number.y + half < y1
    middle = abs((x0 + x1) / 2 - number.x) < 0.3 * number.size
    return inside and middle and x1 - x0 < number.x1 - number.x0 + 1.5 * number.size


def figures_of(row: Row, over: float = 0.0) -> list[Figure]:
    """What may be part of a number: letters, or signs that some programs draw in their place. ``over``:
    how far over their lines they stand."""
    left, right = row.x0 - 0.2 * row.space, row.x1 + row.space
    top, bottom = row.lines[0] - (1 + over) * row.space, row.lines[-1] + row.space
    figures = [
        Figure(q.text, q.x0, q.x1, q.base, (q.y0 + q.y1) / 2, q.size)
        for q in row.page.letters
        if q.text in LETTERS
        and q.upright
        and left < (q.x0 + q.x1) / 2 < right
        and top < q.y0 < bottom
        and SMALLEST * row.space < q.size < LARGEST * row.space
    ]
    # The number of a tuplet over the tab is a sign too, so figures are looked for among the signs only
    # when no letter is one.
    written = any(f.text.isdigit() for f in figures)
    for sign in row.page.symbols:
        text = as_letter(sign, row.space) if left < sign.x0 < right and top < sign.y0 < bottom else None
        if text and not (text.isdigit() and (written or in_bracket(row, sign))):
            size = (sign.y1 - sign.y0) / (2 * HALF_FIGURE)
            figures.append(Figure(text, sign.x0, sign.x1, sign.y1, (sign.y0 + sign.y1) / 2, size))
    return figures


def in_bracket(row: Row, sign: Symbol) -> bool:
    """Does the bracket of a tuplet end at both sides of this number, beside the line of the tab?"""
    high = sign.y1 - sign.y0
    level = [f for f in row.page.flats if sign.y0 < f.y < sign.y1 and f.x1 - f.x0 < 0.5 * (row.x1 - row.x0)]
    before = any(0 < sign.x0 - f.x1 < high for f in level)
    return before and any(0 < f.x0 - sign.x1 < high for f in level)


def as_letter(sign: Symbol, space: float) -> str | None:
    """The letter that a sign of music stands for on a tab. A figure of a time is higher."""
    if sign.y1 - sign.y0 > 1.1 * space:
        return None
    if sign.name.startswith("timeSig") and sign.name[-1].isdigit():
        return sign.name[-1]
    return "x" if sign.name in ("noteheadXBlack", "accidentalDoubleSharp") else None


def groups_on(figures: Iterable[Figure]) -> Iterator[list[Figure]]:
    """Figures of one line that touch and have one size."""
    group: list[Figure] = []
    for figure in sorted(figures, key=lambda f: f.x0):
        if group:
            hole = (figure.x0 - group[-1].x1) / figure.size
            alike = abs(figure.size - group[-1].size) < SAME_SIZE * figure.size
            if not (alike and -OVERLAP < hole < TOUCHING):
                yield group
                group = []
        group.append(figure)
    if group:
        yield group


def on_line(figures: Iterable[Figure], line: float, space: float) -> Iterator[Figure]:
    for figure in figures:
        # A letter x may have its middle on the line, or its foot at the height of the figures.
        # Brackets and points are taken as high as the figures beside them.
        places = [figure.foot - HALF_FIGURE * figure.size]
        if figure.text not in "()[]<>{}.":
            places.append(figure.middle)
        if min(abs(y - line) for y in places) < ON_LINE * space:
            yield figure


def parted(group: Sequence[Figure]) -> Iterator[Sequence[Figure]]:
    """A group as it is, or the numbers in it when it is too high for one fret."""
    text = "".join(f.text for f in group)
    if NUMBER.fullmatch(text) and (not text.isdigit() or int(text) <= HIGHEST_FRET):
        yield group
        return
    for found in re.finditer(r"[(\[<{](?:\d{1,2}(?:\.\d)?|[xX×✕])[)\]>}]|[xX×✕]|\d", text):
        yield group[found.start() : found.end()]


def number_of(group: Sequence[Figure], string: int, line: float) -> Number | None:
    found = NUMBER.fullmatch("".join(f.text for f in group))
    if not found:
        return None
    opens, fret, tenth, cross, closes = found.groups()
    if CLOSES.get(opens, "") != closes:
        return None
    inner = group[len(opens) : len(group) - len(closes)]
    return Number(
        string=string,
        fret=0 if cross else int(fret),
        dead=bool(cross),
        x=(inner[0].x0 + inner[-1].x1) / 2,
        x0=group[0].x0,
        x1=group[-1].x1,
        y=line,
        size=inner[0].size,
        bracket={"": "", "<": "<"}.get(opens, "("),
        tenth=int(tenth or 0),
    )


def belongs(small: Number, numbers: Iterable[Number], usual: float) -> bool:
    """Give a small number in brackets to the one before it: where a harmonic is touched, or a trill."""
    before = [n for n in numbers if n.string == small.string and n.x < small.x and not n.small]
    last = max(before, key=lambda n: n.x, default=None)
    if last is None or small.x0 - last.x1 > BEHIND * usual:
        return False
    last.behind = small
    return True


def columns_of(numbers: Iterable[Number]) -> list[Column]:
    """Numbers on different strings, one over the other, are one beat."""
    columns: list[list[Number]] = []
    for number in sorted(numbers, key=lambda n: (n.x, n.string)):
        for column in columns[-3:]:
            first = column[0]
            near = abs(first.x - number.x) < ONE_COLUMN * number.size
            free = all(n.string != number.string for n in column)
            if near and free and first.small == number.small:
                column.append(number)
                break
        else:
            columns.append([number])
    return [
        Column(
            x=sum(n.x for n in column) / len(column),
            x0=min(n.x0 for n in column),
            x1=max(n.right for n in column),
            small=column[0].small,
            ring=all(n.ring for n in column),
            part_in_ring=any(n.ring for n in column) and not all(n.ring for n in column),
            things=sorted(column, key=lambda n: n.string),
        )
        for column in columns
    ]
