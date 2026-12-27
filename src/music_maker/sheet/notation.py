"""The notes of a page as they are drawn: heads on their stems, rests, dots, and the staff each is on.

    notation_of(page)    kept while the rows of this page are read
    .beats(staff)        what is played on a staff, from the left, with its length but not its tuplet

A whole page is sorted at once, because a head far over a staff may belong to the one above it.
Every distance is in staff spaces.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Sequence

from .angles import angles_of, at_end
from .heads import (
    HEADS,
    Beat,
    Head,
    Ledgers,
    Stem,
    on_stem,
    settle_staff,
    sizes,
    stand_together,
    without_stem,
)
from .lines import Staff, single_lines, staves_of
from .page import Block, Page, Symbol
from .reading import Row
from .rests import dots_that_lengthen, give_dots, rests_of_page
from .symbols import SAME_SHAPE, symbols
from .systems import on_page

FLAGS = {"flag8th": 1, "flag16th": 2, "flag32nd": 3, "flag64th": 4}
# A stem is longer than this, and one that carries no usual head and is shorter is that of a grace note.
STEM, GRACE_STEM = 1.2, 2.75
# How far a stem may be from the side of its head, and end before it.
TOUCHES, SHORT_OF, SHORT_OF_CROSS = 0.35, 0.7, 1.0
# How thick a beam is, and how far apart two of them are at least.
BEAM = (0.25, 0.95)
BEAMS_APART = 0.35
# How wide the short beams across a stem are, which repeat its notes quickly.
STROKE = (0.8, 1.9)
# How far a stem may be from the end of its beam, and end before it.
BESIDE_BEAM, PAST_END = 0.12, 0.15


class Notation:
    def __init__(self, page: Page):
        self.page = page
        self.used: set[int] = set()  # the signs that a rule has given to something, by their id
        self.staves = staves_of(page)
        self.system_of = systems_by_staff(page)
        self.singles = single_lines(page, self.staves)  # staves that are not read
        self.blocks = list(page.blocks)
        self.space = sign_space(page, self.staves)
        self.written = [s for s in self.staves if s.kind == "staff"]
        self.ledgers = Ledgers(self.written, page.flats, self.space)
        self.stems = sorted(
            (
                Stem(u.x, u.y0, u.y1)
                for u in page.uprights
                if u.y1 - u.y0 > STEM * self.space and u.thick < 0.35 * self.space
            ),
            key=lambda s: s.x,
        )
        self.places = [stem.x for stem in self.stems]
        self.flags = [(q, count) for q in page.symbols for flag, count in FLAGS.items() if is_flag(q, flag)]
        self.angles = angles_of(page, self.space)
        self.heads = self.heads_of_page()
        self.join_heads()
        for stem in self.stems:
            if stem.heads:
                self.measure(stem)
        self.dots = dots_that_lengthen(self)
        self.rests, self.rests_between = rests_of_page(self)
        # Of the rests between two staves, once they are asked for.
        self.owners: dict[tuple[float, float], Staff] = {}
        self.kept: dict[int, list[Beat]] = {}
        self.numbers = None  # of tuplets, once they are asked for
        self.edges: dict[int, list[float]] = {}  # of the bars, for the staves whose rows were asked for

    # --- heads -------------------------------------------------------------------

    def heads_of_page(self) -> list[Head]:
        """Every head with its staff. One that no staff claims, such as that of a tempo mark, is left out."""
        found = []
        for q in self.page.symbols:
            if q.name in HEADS and (staff := self.ledgers.owner((q.x0 + q.x1) / 2, q.y)):
                found.append(Head(q.x0, q.x1, q.y, *HEADS[q.name], q.size, staff))
                self.used.add(id(q))
        return found

    def join_heads(self) -> None:
        """Put the heads on their stems, and find out which are those of grace notes."""
        unsure = []
        for head in self.heads:
            stems = self.stems_beside(head)
            if len(stems) == 1:
                give_stem(head, stems[0][1])
            elif stems:
                unsure.append((head, stems))
        for head, stems in unsure:
            give_stem(head, best_stem(head, stems))
        small = sizes(self.heads, lambda h: h.shape)
        unsure: dict[str, list[tuple[Head, bool]]] = defaultdict(list)
        for stem in (s for s in self.stems if s.heads):
            settle_staff(stem)
            if any(small[id(h)] is None for h in stem.heads):
                # The size does not tell: a grace note has a short stem too, and no usual head on it.
                reach = max(max(abs(h.y - stem.y0), abs(h.y - stem.y1)) for h in stem.heads)
                short = reach < GRACE_STEM * stem.heads[0].staff.space
                grace = short and all(small[id(h)] is not False for h in stem.heads)
                for head in stem.heads:
                    if small[id(head)] is None:
                        unsure[head.shape].append((head, grace))
            if any(not small[id(h)] for h in stem.heads):
                for head in stem.heads:
                    if small[id(head)]:
                        head.stem = None
                stem.heads = [h for h in stem.heads if h.stem]
        for heads in unsure.values():
            if sum(grace for _, grace in heads) > 0.7 * len(heads):
                small |= {id(head): grace for head, grace in heads}
        for head in self.heads:
            head.grace = bool(small[id(head)])
            if head.grace and head.stem and at_end(head, self.angles, self.space):
                head.stem.heads.remove(head)  # a line of the bar, which the end of a bend may touch
                head.stem = None
            # Two fonts draw the hole differently. A half note has a stem, and a whole note never.
            if head.shape == "round" and head.kind != "black":
                head.kind = "half" if head.stem else "whole"

    def stems_beside(self, head: Head) -> list[tuple[float, Stem]]:
        """The stems that touch a side of this head, or the middle of a cross in some fonts, and how far
        each is."""
        space = head.staff.space
        # The stem of a cross ends at its upper corners.
        short_of = (SHORT_OF if head.shape == "round" else SHORT_OF_CROSS) * space
        near: list[tuple[float, Stem]] = []
        for i in range(
            bisect_left(self.places, head.x0 - 0.4 * space), bisect_right(self.places, head.x1 + 0.4 * space)
        ):
            stem = self.stems[i]
            away = min(abs(stem.x - head.x0), abs(stem.x - head.x1))
            ends_in = min(abs(stem.y0 - head.y), abs(stem.y1 - head.y)) < short_of
            past = max(stem.y0 - head.y - 0.3 * space, head.y - stem.y1 - 0.3 * space, 0.0)
            if head.shape != "round" and head.x0 < stem.x < head.x1 and ends_in:
                away, past = 0.1 * space, 0.0
            level = stem.y0 - short_of < head.y < stem.y1 + short_of
            if away < TOUCHES * space and level:
                # Two stems of two voices can stand on one line, and each ends at its own head.
                near.append((away + past, stem))
        return near

    # --- lengths -----------------------------------------------------------------

    def measure(self, stem: Stem) -> None:
        """Which way a stem goes, and what hangs at its free end."""
        high, low = min(h.y for h in stem.heads), max(h.y for h in stem.heads)
        stem.up = high - stem.y0 > stem.y1 - low
        inner = abs((high if stem.up else low) - stem.end)
        self.count_tails(stem, stem.heads[0].staff.space, inner)

    def count_tails(self, stem: Stem, space: float, inner: float) -> None:
        """Count the beams or flags at the free end. ``inner`` is how long the stem is up to its heads."""
        sign = 1 if stem.up else -1
        levels = []
        for block in self.blocks:
            crossing = beam_at(block, stem.x, BESIDE_BEAM * space)
            if crossing and is_stroke(block, stem.x, space):
                if stem.y0 < crossing[0] < stem.y1:
                    stem.strokes.append(block)
                continue
            if crossing and BEAM[0] * space < crossing[1] < BEAM[1] * space:
                along = (crossing[0] - stem.end) * sign
                # A beam past the end is not that of this stem, but of a tab under the staff.
                past = crossing[1] / 2 + PAST_END * space
                if -past < along < min(4.2 * space, inner + 0.3 * space):
                    levels.append(crossing[0])
                    stem.beams.append(block)
        levels.sort()
        beams = sum(i == 0 or y - levels[i - 1] > BEAMS_APART * space for i, y in enumerate(levels))
        flags = [
            (q, count)
            for q, count in self.flags
            if abs(q.x0 - stem.x) < 0.4 * space and q.y0 - 0.7 * space < stem.end < q.y1 + 0.7 * space
        ]
        self.used |= {id(q) for q, _ in flags}
        stem.tails = max(beams, *(count for _, count in flags), 0)

    # --- beats -------------------------------------------------------------------

    def space_of(self, staff: Staff) -> float:
        """The space that the signs of a staff are drawn for. The lines of a tab are farther apart."""
        return staff.space if staff.kind == "staff" else self.space

    def staff_of(self, row: Row) -> Staff:
        staff = min(self.staves, key=lambda s: abs(s.top - row.lines[0]) + abs(s.x0 - row.x0))
        self.edges[id(staff)] = [x for bar in row.bars for x in (bar.x0, bar.x1)]
        return staff

    def on_single_line(self, x: float, y: float) -> bool:
        """Does a sign stand at a staff with one line, and not at one that is read?"""
        lines = [line for line in self.singles if line.x0 < x < line.x1]
        away = min((abs(line.y - y) for line in lines), default=float("inf"))
        staves = [s for s in self.staves if s.x0 < x < s.x1]
        return away < min((s.away(y, y) * s.space for s in staves), default=float("inf"))

    def together(self, one: Staff, other: Staff) -> bool:
        """Are two staves played at the same time?"""
        system = self.system_of.get((one.top, one.x0))
        return system is not None and system == self.system_of.get((other.top, other.x0))

    def beats(self, staff: Staff) -> list[Beat]:
        """What is played on a staff, from the left. Of a tab, only the rests."""
        if id(staff) not in self.kept:
            beats = [*self.chords(staff), *self.rests.get(id(staff), [])]
            give_dots(self, beats, self.space_of(staff))
            self.kept[id(staff)] = sorted(beats, key=lambda b: b.x)
        return self.kept[id(staff)]

    def chords(self, staff: Staff) -> list[Beat]:
        """The chords of a staff. A small head without a stem is no grace note: see ``shown``."""
        heads = sorted((h for h in self.heads if h.staff is staff), key=lambda h: h.x)
        beats, done = [], set()
        for stem in (h.stem for h in heads if h.stem):
            if id(stem) not in done:
                done.add(id(stem))
                beats.append(on_stem(stem, [h for h in stem.heads if h.staff is staff]))
        groups: list[list[Head]] = []
        for head in (h for h in heads if not h.stem and not h.grace):
            if groups and stand_together(groups[-1], head):
                groups[-1].append(head)
            else:
                groups.append([head])
        return beats + [without_stem(group) for group in groups]

    def shown(self, staff: Staff) -> list[Beat]:
        """The small heads without a stem: they show where a bend begins or ends."""
        return [without_stem([h]) for h in self.heads if h.staff is staff and h.grace and not h.stem]


# --- heads on stems ----------------------------------------------------------------


def give_stem(head: Head, stem: Stem) -> None:
    head.stem = stem
    stem.heads.append(head)


def best_stem(head: Head, stems: Sequence[tuple[float, Stem]]) -> Stem:
    """Which of the stems that touch a head is its own. ``stems``: how far each is, and the stem."""
    space = head.staff.space

    def cost(near: tuple[float, Stem]) -> float:
        away, stem = near
        # A stem that goes up is on the right of its heads: only one pushed aside by its neighbour is not.
        heights = [head.y, *(h.y for h in stem.heads)]
        up = stem.y1 - max(heights) < min(heights) - stem.y0
        aside = 0.0 if up == (stem.x > head.x) else 0.2 * space
        # Two voices on one note are printed as two heads on one place, one for each stem.
        twice = any(abs(h.x - head.x) + abs(h.y - head.y) < 0.2 * space for h in stem.heads)
        return away + aside + (space if twice else 0.0)

    return min(stems, key=cost)[1]


# --- the space of the signs --------------------------------------------------------


def systems_by_staff(page: Page) -> dict[tuple[float, float], int]:
    """Which system of the page each staff is in, by where the staff begins."""
    return {(row.top, row.staff.x0): i for i, system in enumerate(on_page(page)) for row in system.rows}


def sign_space(page: Page, staves: Sequence[Staff]) -> float:
    """The usual space of the staves; under tabs alone, the one that the signs were measured with."""
    spaces = sorted(s.space for s in staves if s.kind == "staff")
    if spaces:
        return spaces[len(spaces) // 2]
    if not staves:
        return 1.0
    lines = min(s.space for s in staves)
    known = symbols()
    areas = defaultdict(list)
    for name, width, height in zip(known.names, known.width, known.height, strict=True):
        areas[SAME_SHAPE.get(name, name)].append((width * height) ** 0.5)
    found = sorted(
        ((q.x1 - q.x0) * (q.y1 - q.y0)) ** 0.5 / q.size / area
        for q in page.symbols
        if q.name != "augmentationDot" and q.likeness > 0.85
        for area in areas[q.name]
    )
    if not found:
        return lines / 1.5
    usual = max(found, key=lambda a: sum(abs(b / a - 1) < 0.01 for b in found))
    return min(max(float(usual), lines / 2.2), lines)


# --- strokes -----------------------------------------------------------------------


def is_flag(symbol: Symbol, flag: str) -> bool:
    return symbol.name in (f"{flag}Up", f"{flag}Down")


def is_stroke(block: Block, x: float, space: float) -> bool:
    """Is a shape short, sloping and with its middle at this place? A piece of a beam has a stem at its end."""
    xs = [p[0] for p in block.points]
    left, right = min(xs), max(xs)
    return STROKE[0] * space < right - left < STROKE[1] * space and abs((left + right) / 2 - x) < 0.15 * (
        right - left
    )


def beam_at(block: Block, x: float, near: float) -> tuple[float, float] | None:
    """The middle and the thickness of a shape where an upright line at ``x`` crosses it."""
    left = min(p[0] for p in block.points)
    right = max(p[0] for p in block.points)
    if not left - near <= x <= right + near or right - left < 0.5 * near:
        return None
    x = min(max(x, left), right)
    crossed = []
    for (ax, ay), (bx, by) in zip(block.points, [*block.points[1:], block.points[0]], strict=True):
        if min(ax, bx) - 1e-3 <= x <= max(ax, bx) + 1e-3 and abs(ax - bx) > 1e-3:
            crossed.append(ay + (by - ay) * (x - ax) / (bx - ax))
    if not crossed:
        return None
    return (min(crossed) + max(crossed)) / 2, max(crossed) - min(crossed)


def bar_at(row: Row, x: float) -> int:
    """Which bar of a row a place is in, from 0, or -1. A row does not hold the bars that are only counted,
    and the signs of such a rest of many bars belong to no other."""
    index = max(sum(bar.x0 <= x for bar in row.bars) - 1, 0)
    inside = row.bars and row.bars[index].x0 - row.space < x < row.bars[index].x1 + row.space
    return index if inside else -1


# --- one page at a time --------------------------------------------------------------

_kept: list[Notation] = []


def notation_of(page: Page) -> Notation:
    """The notation of a page, sorted once for all its rows."""
    if not _kept or _kept[0].page is not page:
        _kept[:] = [Notation(page)]
    return _kept[0]
