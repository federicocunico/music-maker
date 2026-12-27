"""Join the staves that are played together into systems, from the top of a page to its bottom."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from itertools import pairwise

from .lines import Staff, staves_of
from .page import Page, Symbol, Upright
from .words import Word, words_of

# The lines of a tab are this much farther apart than those of a staff printed in the same size.
TAB_LINES = 1.45
# What belongs to a system from above is at most this far from it, in staff spaces.
ABOVE = 16
# The line at the left of a system may have a hole where a staff is hidden. Two systems are farther
# apart than this, but for a wider hole there must be another reason to see one system.
HOLE, WIDE_HOLE = 2.75, 5.5
# What is shorter than this part of the widest staff, and has no clef, is no staff.
SHORT = 0.4
# A bracket begins and ends this near to the staves it holds. A frame around the page goes past them.
OF_BRACKET = 2.0
CLEFS = {
    "gClef": "G",
    "fClef": "F",
    "cClef": "C",
    "unpitchedPercussionClef": "drums",
    "6stringTabClef": "tab",
    "4stringTabClef": "tab",
}


@dataclass
class Row:
    """One staff in one system."""

    staff: Staff
    clef: str | None  # G, F, C, drums, tab; None when none was read
    octave: int = 0  # by how many octaves the clef moves what is written
    line: int = 0  # the place that the clef names, in half spaces from the last line up

    @property
    def kind(self) -> str:
        return "drums" if self.clef == "drums" else self.staff.kind

    @property
    def strings(self) -> int | None:
        return len(self.staff.lines) if self.staff.kind == "tab" else None

    @property
    def top(self) -> float:
        return self.staff.top

    @property
    def bottom(self) -> float:
        return self.staff.bottom

    @property
    def middle(self) -> float:
        return (self.staff.top + self.staff.bottom) / 2

    @property
    def space(self) -> float:
        return self.staff.space


@dataclass
class Bar:
    x0: float
    x1: float
    inside: float  # where the strokes at its left end
    repeat_start: bool = False
    repeat_end: int = 0  # how many times it is played
    double: bool = False
    times: list[tuple[float, tuple[int, int]]] = field(default_factory=list)  # where and what
    count: int = 1  # more for a rest of several bars, printed as one
    number: int = 0
    time: tuple[int, int] = (4, 4)
    tempo: float | None = None
    section: str | None = None
    endings: list[int] = field(default_factory=list)


@dataclass
class System:
    page: Page
    words: Sequence[Word]
    rows: list[Row]
    above: float = 0.0  # where the system before it ends
    bars: list[Bar] = field(default_factory=list)
    order_unsure: bool = False  # it stands beside others, and nothing says which is played first
    # The number that the line after it begins with, and the one that would follow from its bars.
    miscounted: tuple[int, int] | None = None
    jumps: list[tuple[float, str]] = field(default_factory=list)  # where, and what: D.S., Fine...

    @property
    def top(self) -> float:
        return self.rows[0].top

    @property
    def bottom(self) -> float:
        return self.rows[-1].bottom

    @property
    def x0(self) -> float:
        return self.rows[0].staff.x0

    @property
    def x1(self) -> float:
        return self.rows[0].staff.x1

    @cached_property
    def space(self) -> float:
        """The space of the staves; for tabs alone, that of a staff in the same size."""
        staves = [r.space for r in self.rows if r.kind != "tab"]
        return min(staves) if staves else min(r.space for r in self.rows) / TAB_LINES

    @property
    def zone(self) -> tuple[float, float]:
        """From where to where on the page what is written belongs to this system from above."""
        return max(self.above, self.top - ABOVE * self.space), self.top

    def bar_at(self, x: float) -> Bar | None:
        return next((b for b in self.bars if b.x0 <= x < b.x1), None)


def systems_of(pages: Iterable[Page]) -> list[System]:
    """The systems of a sheet in the order in which they are played."""
    systems = [system for page in pages for system in on_page(page)]
    settle_clefs(systems)
    return systems


def on_page(page: Page) -> list[System]:
    words = words_of(page)
    systems: list[System] = []
    staves = staves_of(page)
    widest = max((s.x1 - s.x0 for s in staves), default=0.0)
    for staff in staves:
        row = Row(staff, *clef_of(page, staff))
        signed = any(is_clef(q, staff) for q in page.symbols)
        if not signed and staff.x1 - staff.x0 < SHORT * widest:
            continue  # the short lines of notes far over or under a staff
        over = next((s for s in reversed(systems) if beside(s.rows[-1].staff, staff)), None)
        if over and joined(page, words, over.rows, staff, staves):
            over.rows.append(row)
        else:
            systems.append(System(page, words, [row]))
    for system in systems:
        over = (s for s in systems if s.bottom < system.top and beside(s.rows[0].staff, system.rows[0].staff))
        system.above = max((s.bottom for s in over), default=0.0)
    return in_order(systems)


def in_order(systems: Sequence[System]) -> list[System]:
    """The systems of a page as they are played: line by line, or column by column on a sheet with two pages."""
    lines = sorted(systems, key=lambda s: (s.top, s.x0))
    columns: list[list[System]] = []
    for system in sorted(systems, key=lambda s: s.x0):
        if columns and system.x0 < max(s.x1 for s in columns[-1]):
            columns[-1].append(system)
        else:
            columns.append([system])
    if len(columns) < 2 or len(columns) == len(systems):
        return lines
    down = [system for column in columns for system in sorted(column, key=lambda s: s.top)]
    steps_back = [
        sum(a > b for a, b in pairwise(numbers))
        for order in (lines, down)
        if (numbers := first_numbers(order))
    ]
    if steps_back and steps_back[0] != steps_back[1]:
        return lines if steps_back[0] < steps_back[1] else down
    page = systems[0].page
    if page.width > page.height:
        return down
    for system in systems:
        system.order_unsure = True
    return lines


def first_numbers(systems: Iterable[System]) -> list[int]:
    """The numbers that are printed over the first bars of these systems."""
    found = (number_over(s.words, s.rows[0].staff, s.above) for s in systems)
    return [int(word.text) for word in found if word]


def beside(upper: Staff, lower: Staff) -> bool:
    """Do two staves share more than half of their width? Two systems may stand side by side."""
    shared = min(upper.x1, lower.x1) - max(upper.x0, lower.x0)
    return shared > 0.5 * min(upper.x1 - upper.x0, lower.x1 - lower.x0)


def clef_of(page: Page, staff: Staff) -> tuple[str | None, int, int]:
    """The clef at the start of a staff, by how many octaves it moves the notes, and what it names."""
    first = min((q for q in page.symbols if is_clef(q, staff)), key=lambda q: q.x0, default=None)
    if first is None:
        return ("tab" if staff.kind == "tab" else None), 0, 0
    octave = 1 if first.name.endswith("8va") else -1 if first.name.endswith("8vb") else 0
    return clef_name(first), octave, round(2 * (staff.bottom - first.y) / staff.space)


def clef_name(symbol: Symbol) -> str | None:
    return next((clef for name, clef in CLEFS.items() if symbol.name.startswith(name)), None)


def is_clef(symbol: Symbol, staff: Staff) -> bool:
    space = staff.space
    level = staff.top - 2 * space < (symbol.y0 + symbol.y1) / 2 < staff.bottom + 2 * space
    return level and -1 < (symbol.x0 - staff.x0) / space < 6 and clef_name(symbol) is not None


def joined(
    page: Page, words: Sequence[Word], rows: Sequence[Row], lower: Staff, staves: Sequence[Staff]
) -> bool:
    """Is a staff played together with the rows of a system over it? ``staves`` are all those of the page."""
    upper, space = rows[-1].staff, lower.space
    top, bottom = upper.bottom, lower.top
    left = [
        u for u in page.uprights if abs(u.x - lower.x0) < 0.4 * space and u.y1 > top - 1 and u.y0 < bottom + 1
    ]
    over, under = bar_places(page, upper), bar_places(page, lower)
    same = len(over) == len(under) > 0 and all(
        abs(a - b) < 0.35 * space for a, b in zip(over, under, strict=True)
    )
    # A system has a number over its first bar. Its other staves have none, or only other numbers.
    first = number_over(words, rows[0].staff, 0)
    here = number_over(words, lower, upper.bottom)
    begins = first and here and looks_like(first, here)
    hole = (0.0 if begins else WIDE_HOLE if same or first else HOLE) * space
    if abs(upper.x0 - lower.x0) < space and reaches(
        left, top + 0.15 * space, bottom - 0.3 * space, space, hole
    ):
        return True
    near = OF_BRACKET * space
    held = [
        (u.x, u.x, u.y0, u.y1)
        for u in page.uprights
        if any(abs(u.y0 - s.top) < near for s in staves) and any(abs(u.y1 - s.bottom) < near for s in staves)
    ]
    held += [(q.x0, q.x1, q.y0, q.y1) for q in page.symbols if q.name == "brace"]
    if any(
        lower.x0 - 5 * space < x0 and x1 < lower.x0 + 0.2 * space and y0 < top and y1 > bottom
        for x0, x1, y0, y1 in held
    ):
        return True
    through = {
        round(u.x / space)
        for u in page.uprights
        if u.y0 < upper.top + 0.3 * upper.space
        and u.y1 > lower.bottom - 0.3 * space
        and lower.x0 < u.x < lower.x1 + 0.5 * space
    }
    return len(through) > 1


def number_over(words: Sequence[Word], staff: Staff, above: float) -> Word | None:
    """The number that is printed over the start of a staff, and under ``above``."""
    space = staff.space
    return next(
        (
            w
            for w in words
            if w.upright
            and w.text.isdigit()
            and max(above + 0.6 * space, staff.top - 4.5 * space) < w.y0
            and w.y1 < staff.top + under_top(staff)
            and -1.6 * space < w.x0 - staff.x0 < 8 * space
        ),
        None,
    )


def under_top(staff: Staff) -> float:
    """How far under the first line a number of a bar may end. On that of a tab stand frets."""
    return 0.0 if staff.kind == "tab" else 0.6 * staff.space


def looks_like(one: Word, other: Word) -> bool:
    """Are two texts written in the same way?"""
    same = abs(one.size - other.size) < 0.02 * one.size
    return same and (one.bold, one.italic) == (other.bold, other.italic)


def reaches(strokes: Sequence[Upright], top: float, bottom: float, space: float, hole: float) -> bool:
    """Do these strokes, one after the other, lead from the top to the bottom?

    Where a program hides an empty staff, it leaves a hole in the line, after a piece under the staff.
    """
    at = top
    for stroke in sorted(strokes, key=lambda u: u.y0):
        if stroke.y0 - at > (hole if at > top + 1.5 * space else 0.25 * space):
            return False
        at = max(at, stroke.y1)
    return at >= bottom


def bar_places(page: Page, staff: Staff) -> list[float]:
    """Where strokes as high as the staff cross it, between its two ends."""
    near = 0.3 * staff.space
    found = sorted(
        u.x
        for u in page.uprights
        if u.y0 < staff.top + near
        and u.y1 > staff.bottom - near
        and staff.x0 + staff.space < u.x < staff.x1 - staff.space
    )
    return [x for i, x in enumerate(found) if i == 0 or x - found[i - 1] > near]


def settle_clefs(systems: Sequence[System]) -> None:
    """A clef that was not read is the one of the same staff in the other systems like this one."""
    seen: dict[tuple, Counter] = defaultdict(Counter)
    places = [
        ((tuple(len(r.staff.lines) for r in s.rows), i), row) for s in systems for i, row in enumerate(s.rows)
    ]
    for place, row in places:
        if row.clef:
            seen[place][row.clef, row.octave, row.line] += 1
    for place, row in places:
        if row.clef is None and seen[place]:
            row.clef, row.octave, row.line = seen[place].most_common(1)[0][0]
            if row.clef == "tab":
                row.staff.kind = "tab"
