"""Find the staves of a page: level lines at equal distances that begin and end together.

Used twice: while a page is read, because the size of a sign says little without its staff, and by
the step that joins staves into systems and tracks. Nothing on the page has a size before this, so
the few distances in points here only leave out what no eye could read.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from .page import Block, Flat, Page
from .shapes import Box

# Smallest and largest distance between two lines, in points, and the shortest line. With a larger limit,
# lines of different staves look like one tab.
SMALLEST, LARGEST = 2.4, 18.0
SHORTEST = 24.0
# How thick the lines of a staff are at most, in the distance between two of them.
THICKEST = 0.35
# Strokes whose heights differ by less are one line, in points: some programs draw it in pieces.
SAME_LINE = 0.4

# A stem is longer than this beyond its beam, in spaces.
FROM_BEAM = 1.6

# Says whether what is written at this height, from one place to another, hides the line there.
Cover = Callable[[float, float, float], bool]


@dataclass
class Staff:
    """One staff of one system. ``kind`` is a guess from the number of lines: a tab may have five."""

    lines: tuple[float, ...]
    x0: float
    x1: float
    kind: str  # staff or tab

    @property
    def top(self) -> float:
        return self.lines[0]

    @property
    def bottom(self) -> float:
        return self.lines[-1]

    @property
    def space(self) -> float:
        """The distance between two lines."""
        return (self.bottom - self.top) / (len(self.lines) - 1)

    def away(self, y0: float, y1: float) -> float:
        """How far something is above or below the staff, in its own spaces; 0 when it is on it."""
        return max(self.top - y1, y0 - self.bottom, 0) / self.space


@dataclass(frozen=True)
class Line:
    y: float
    x0: float
    x1: float
    thick: float = 0.0

    def beside(self, other: Line, near: float) -> bool:
        """Do both lines begin and end at the same places?"""
        return abs(self.x0 - other.x0) < near and abs(self.x1 - other.x1) < near


def staves_of(page: Page) -> list[Staff]:
    """The staves of a page that has been read, with their kind."""
    written = [(q.x0, q.y0, q.x1, q.y1) for q in [*page.letters, *page.symbols, *page.unknown]]
    staves = find_staves(page.flats, cover(written))
    signs = [q for q in page.symbols if q.name == "6stringTabClef"]
    letters = [(q.text, (q.x0 + q.x1) / 2, (q.y0 + q.y1) / 2) for q in page.letters if q.text in "TAB"]
    settle_kinds(staves, letters, lambda s: any(at_start(s, (q.x0, q.y0, q.x1, q.y1)) for q in signs))
    return staves


def single_lines(page: Page, staves: Sequence[Staff]) -> list[Line]:
    """The lines of staves with less than four, such as that of a tambourine: as long as the staves of the
    page, with heads or the sign for drums on them."""
    signs = [q for q in page.symbols if q.name.startswith(("notehead", "unpitchedPercussionClef"))]
    found = []
    for line in joined(page.flats, cover([(q.x0, q.y0, q.x1, q.y1) for q in signs])) if staves else ():
        beside = next((s for s in staves if line.beside(Line(s.top, s.x0, s.x1), s.space)), None)
        if beside is None or any(
            s.away(line.y, line.y) < 0.5 and s.x0 < line.x1 and line.x0 < s.x1 for s in staves
        ):
            continue
        near = 0.3 * beside.space
        if any(line.x0 < q.x0 < line.x1 and abs((q.y0 + q.y1) / 2 - line.y) < near for q in signs):
            found.append(line)
    return found


def cover(boxes: Iterable[Box]) -> Cover:
    """Something written hides a line when it stands in the middle of a gap, on the height of the line."""
    rows: dict[int, list[Box]] = defaultdict(list)
    for x0, y0, x1, y1 in boxes:
        x, wide, high = (x0 + x1) / 2, 0.3 * (x1 - x0), 0.3 * (y1 - y0)
        for row in range(math.floor((y0 - high) / 10), math.floor((y1 + high) / 10) + 1):
            rows[row].append((x - wide, y0 - high, x + wide, y1 + high))

    def hidden(y: float, x0: float, x1: float) -> bool:
        return any(a < x1 and x0 < c and b < y < d for a, b, c, d in rows.get(math.floor(y / 10), ()))

    return hidden


def settle_kinds(
    staves: list[Staff], letters: Sequence[tuple[str | None, float, float]], has_sign: Callable[[Staff], bool]
) -> None:
    """A tab of five lines has its sign or the letters T, A and B, or narrower lines in the staff over it."""
    five = [s for s in staves if s.kind == "staff"]
    for s in five:
        over = any(
            o.space < 0.85 * s.space and abs(o.x0 - s.x0) < s.space and o.top < s.top
            for o in five
            if o is not s
        )
        start = {t for t, x, y in letters if s.x0 < x < s.x0 + 5 * s.space and s.top < y < s.bottom}
        if over or {"T", "A", "B"} <= start or has_sign(s):
            s.kind = "tab"


def at_start(staff: Staff, sign: Box) -> bool:
    """Is this sign where a staff has its clef, and as high as one?"""
    x0, y0, _, y1 = sign
    space = staff.space
    inside = staff.top - space < y0 and y1 < staff.bottom + space
    return staff.x0 - space < x0 < staff.x0 + 6 * space and inside and y1 - y0 > 2 * space


def find_staves(flats: Iterable[Flat], hidden: Cover) -> list[Staff]:
    """The staves of a page from the top. A line that makes room for a number is joined again."""
    lines = joined(flats, hidden)
    staves: list[Staff] = []
    used: set[int] = set()
    for i, first in enumerate(lines):
        if i in used:
            continue
        rows = ladder(lines, i, used)
        if len(rows) >= 4:
            used.update(rows)
            kind = "staff" if len(rows) == 5 else "tab"
            staves.append(Staff(tuple(lines[k].y for k in rows), first.x0, first.x1, kind))
    return sorted((s for s in staves if not any(beyond(s, o) for o in staves)), key=lambda s: (s.top, s.x0))


def joined(flats: Iterable[Flat], hidden: Cover) -> list[Line]:
    """The long level lines of a page, each in one piece."""
    rows: list[tuple[float, list[Flat]]] = []
    for flat in sorted(flats, key=lambda f: (f.y, f.x0, f.x1)):
        if rows and flat.y - rows[-1][0] < SAME_LINE:
            rows[-1][1].append(flat)
        else:
            rows.append((flat.y, [flat]))
    lines = []
    for _, same in rows:
        pieces = [(f.x0, f.x1) for f in same]
        # A short stroke a little higher must not move the whole line.
        long = max(sum(f.x1 - f.x0 for f in same), 0.001)
        y = sum(f.y * (f.x1 - f.x0) for f in same) / long
        thick = sum(f.thick * (f.x1 - f.x0) for f in same) / long
        whole: list[list[float]] = []
        for x0, x1 in sorted(pieces):
            if whole and (x0 - whole[-1][1] < 1 or hidden(y, whole[-1][1], x0)):
                whole[-1][1] = max(whole[-1][1], x1)
            else:
                whole.append([x0, x1])
        lines += [Line(y, x0, x1, thick) for x0, x1 in whole if x1 - x0 > SHORTEST]
    return sorted(lines, key=lambda line: (line.y, line.x0, line.x1))


def ladder(lines: Sequence[Line], first: int, used: set[int]) -> list[int]:
    """The longest row of lines under this one at equal distances, itself included."""
    top = lines[first]
    below = [
        j
        for j in range(first + 1, len(lines))
        if j not in used and lines[j].beside(top, 3) and lines[j].y - top.y < 7 * LARGEST
    ]
    best: list[int] = []
    # The next line is not always the second of the staff: a stroke may lie between them.
    for j in below[:3]:
        gap = lines[j].y - top.y
        if top.thick > THICKEST * gap:
            continue  # four beams, one over the other
        if not (SMALLEST < gap < LARGEST and top.x1 - top.x0 > 6 * gap and lines[j].beside(top, 0.4 * gap)):
            continue
        rows = [first, j]
        for k in below:
            step = lines[k].y - lines[rows[-1]].y
            if k != j and abs(step - gap) < 0.04 * gap + 0.05 and lines[k].beside(top, 0.4 * gap):
                rows.append(k)
        if len(rows) > len(best):
            best = rows
    return best


def beyond(small: Staff, staff: Staff) -> bool:
    """Is this a pile of long ledger lines over or under a wider staff?"""
    space = staff.space
    inside = staff.x0 - 0.3 * space <= small.x0 and small.x1 <= staff.x1 + 0.3 * space
    shorter = staff.x1 - staff.x0 > small.x1 - small.x0 + 0.5 * space
    next_to = min(abs(small.top - staff.bottom - space), abs(staff.top - small.bottom - space)) < 0.2 * space
    return small is not staff and inside and shorter and next_to and abs(space - small.space) < 0.08 * space


def carries_stems(page: Page, block: Block, space: float) -> bool:
    """Is a thick level bar a beam? Its stems go far to one side, and the ends of a rest of many bars do not."""
    xs, ys = zip(*block.points, strict=True)
    left, right, top, bottom = min(xs) - 0.2 * space, max(xs) + 0.2 * space, min(ys), max(ys)
    return any(
        left < u.x < right
        and u.y0 < bottom
        and u.y1 > top
        and max(top - u.y0, u.y1 - bottom) > FROM_BEAM * space
        for u in page.uprights
    )
