"""Arrows over a tab: bends with their size, and strokes of the hand over the strings.

    read(group)   bends on their notes, strokes on their beats

A bend is a curve that starts at a number and ends in an arrowhead with its size beside it. Another
one from there goes on up, or down again. Heights are in quarter tones: "full" is 4.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .beats import Beat, Group
from .labels import lines_in
from .page import Letter, Point

# Arrowheads that are signs of a font, and whether they point up.
ARROWHEADS = {"arrowheadBlackUp": True, "arrowheadBlackDown": False}
# One that is drawn is this wide and high, in spaces of the staves.
SMALLEST, LARGEST = 0.3, 1.6
# How far a line may end from the point of its arrowhead, across and along.
ASIDE, ALONG = 0.3, 1.3
PARTS = {"": 0, "¼": 1, "1/4": 1, "½": 2, "1/2": 2, "¾": 3, "3/4": 3}
SIZE = re.compile(r"(?<![\w.])([-−+]?)(\d?) ?(1/4|1/2|3/4|[¼½¾])?(?![\w/.])|\b(full)\b", re.I)
# How far a size may be from its arrow, across and up.
SIZE_ASIDE, SIZE_OVER = 2.0, 1.2
FULL = 4


@dataclass(eq=False)
class Size:
    value: int
    x: float
    base: float
    letters: Sequence[Letter]


@dataclass(eq=False)
class Arrow:
    point: Point
    start: Point
    up: bool
    straight: bool
    note: dict | None = None
    beat: Beat | None = None


def read(group: Group) -> None:
    Bends(group).read()


class Bends:
    def __init__(self, group: Group):
        self.group = group
        assert group.tab
        self.top, self.space, self.unit = group.tab.lines[0], group.tab.space, group.unit
        self.sizes = list(sizes_in(group))
        self.arrows = sorted(self.find_arrows(), key=lambda a: (a.start[0], a.point[0]))
        self.heights: dict[int, tuple[dict, list[int]]] = {}  # by note

    def read(self) -> None:
        for arrow in self.arrows:
            if self.is_stroke(arrow):
                self.stroke(arrow)
            elif arrow.straight and not arrow.up:
                self.doubt(arrow)
            else:
                self.bend(arrow)
        for note, heights in self.heights.values():
            note["bend"] = curve(heights)

    def doubt(self, arrow: Arrow, text: str = "There is an arrow here that is not understood.") -> None:
        self.group.doubts.append((arrow.point[0], text))

    # Arrows

    def heads(self) -> Iterator[tuple[object, Point, bool]]:
        """What an arrow can end in, as its point and whether it goes up: a small triangle, or a sign."""
        for block in self.group.page.blocks:
            if len(block.points) == 3:
                xs, ys = zip(*block.points, strict=True)
                wide, high = (max(xs) - min(xs)) / self.unit, (max(ys) - min(ys)) / self.unit
                up = sorted(ys)[1] - min(ys) > (max(ys) - min(ys)) / 2
                if SMALLEST < wide < LARGEST and SMALLEST < high < LARGEST:
                    yield block, min(block.points, key=lambda p: p[1] if up else -p[1]), up
        for symbol in self.group.page.symbols:
            if symbol.name in ARROWHEADS:
                up = ARROWHEADS[symbol.name]
                yield symbol, ((symbol.x0 + symbol.x1) / 2, symbol.y0 if up else symbol.y1), up

    def find_arrows(self) -> Iterator[Arrow]:
        """The arrows over or on the tab, each with the line that ends in it."""
        row, top = self.group.row, self.group.zones[0][0] - self.space
        for head, point, up in self.heads():
            if not (
                top < point[1] < row.lines[-1] + 2 * row.space and row.x0 < point[0] < row.x1 + self.unit
            ):
                continue
            self.group.taken.add(id(head))
            found = self.curve_to(point, up) or self.straight_to(point)
            arrow = Arrow(point, *(found or (point, up, False)))
            arrow.up = up
            if found:
                yield arrow
            else:
                self.doubt(arrow)

    def curve_to(self, point: Point, up: bool) -> tuple[Point, bool, bool] | None:
        """Where the curve starts that ends at this point. The next one may start beside it."""
        for curve in (c for c in self.group.page.curves if not c.filled):
            ends = curve.points[0], curve.points[-1]
            for start, end in (ends, ends[::-1]):
                forward = start[0] < end[0] and (start[1] > end[1]) == up
                if forward and self.meets(end, point, ASIDE):
                    self.group.taken.add(id(curve))
                    return start, True, False
        return None

    def straight_to(self, point: Point) -> tuple[Point, bool, bool] | None:
        lines = [(((u.x, u.y0), (u.x, u.y1)), u) for u in self.group.page.uprights]
        lines += [(((s.x0, s.y0), (s.x1, s.y1)), s) for s in self.group.page.slanted]
        for ends, line in lines:
            for start, end in (ends, ends[::-1]):
                steep = abs(start[0] - end[0]) < 0.8 * self.unit and abs(start[1] - point[1]) > self.unit
                if steep and self.meets(end, point, 0.2):
                    self.group.taken.add(id(line))
                    return start, True, abs(start[0] - end[0]) < 0.05 * self.unit
        return None

    def meets(self, end: Point, point: Point, aside: float) -> bool:
        return abs(end[0] - point[0]) < aside * self.unit and abs(end[1] - point[1]) < ALONG * self.unit

    # Strokes of the hand

    def is_stroke(self, arrow: Arrow) -> bool:
        """A straight arrow over the strings, beside their numbers. One that leaves from a number is a bend."""
        long_enough = abs(arrow.start[1] - arrow.point[1]) > 1.5 * self.space
        from_number = any(abs(n.x - arrow.point[0]) < 0.4 * self.unit for n in self.group.numbers)
        inside = arrow.point[1] > self.top - 0.6 * self.space
        return arrow.straight and long_enough and (inside or not from_number)

    def stroke(self, arrow: Arrow) -> None:
        """From the low strings to the high ones, which are on top, is down."""
        x = arrow.point[0]
        beats = [b for b in self.group.beats if -0.3 * self.unit < b.x0 - x < 2.5 * self.unit]
        if beats:
            beats[0].sign("brush", "down" if arrow.up else "up")
        else:
            self.doubt(arrow)

    # Bends

    def bend(self, arrow: Arrow) -> None:
        """Add where this arrow goes to the bend of its note."""
        self.find_note(arrow)
        size = self.size_of(arrow)
        if arrow.note is None:
            self.doubt(arrow, "There is no note at this bend.")
            return
        if size is None:
            self.doubt(arrow, "The size of this bend is not printed, so a full one was taken.")
            size = FULL
        first: list[int] = [] if arrow.straight else [0]
        self.heights.setdefault(id(arrow.note), (arrow.note, first))[1].append(size)

    def find_note(self, arrow: Arrow) -> None:
        """The number a bend starts from, or the one of the bend that this one goes on from."""
        x, y = arrow.start
        if arrow.straight:  # the string is bent before it sounds: right over the number
            over = [n for n in self.group.numbers if abs(n.x - arrow.point[0]) < 1.2 * self.unit]
            if over:
                self.give(arrow, max(over, key=lambda n: n.string))
            return
        line = (y - self.top) / self.space
        string = len(self.group.row.lines) - 1 - round(line)
        if 0 <= string < len(self.group.row.lines) and abs(line - round(line)) < 0.3:
            before = [n for n in self.group.on_string(string) if n.x < x + 0.3 * self.unit]
            if before and x - before[-1].right < 3 * self.unit:
                self.give(arrow, before[-1])
            elif before:
                self.hold(arrow, x, string, before[-1].fret)
            return
        for other in self.arrows:
            if other is not arrow and other.note and self.meets(other.point, arrow.start, ALONG):
                arrow.note, arrow.beat = other.note, other.beat
                self.go_on(arrow)
                return

    def give(self, arrow: Arrow, number) -> None:
        arrow.note, arrow.beat = number.note, self.group.beat_of(number)

    def hold(self, arrow: Arrow, x: float, string: int, fret: int) -> None:
        """A bend from a note that is held over, which has no number of its own."""
        beats = [b for b in self.group.beats if b.x < x + 0.3 * self.unit]
        if beats:
            arrow.beat, arrow.note = beats[-1], self.group.held_note(beats[-1], string, fret)

    def go_on(self, arrow: Arrow) -> None:
        """A curve that goes on over a later beat, where the note is held, belongs to that beat."""
        assert arrow.beat and arrow.note
        string, fret = arrow.note["string"], arrow.note["fret"]
        for beat in self.group.beats:
            later = beat.x > arrow.beat.x and abs(beat.x - arrow.start[0]) < ALONG * self.unit
            if later and not any(n.string == string for n in beat.numbers):
                reached = self.heights[id(arrow.note)][1][-1] if id(arrow.note) in self.heights else 0
                arrow.beat, arrow.note = beat, self.group.held_note(beat, string, fret)
                self.heights.setdefault(id(arrow.note), (arrow.note, [reached]))
                return

    def size_of(self, arrow: Arrow) -> int | None:
        x, y = arrow.point
        if not arrow.up and y > self.top - 0.6 * self.space:
            return 0  # back on the string
        near = [
            s
            for s in self.sizes
            if abs(s.x - x) < SIZE_ASIDE * self.unit
            and abs(s.base - y) < SIZE_OVER * self.unit
            and not any(id(q) in self.group.taken for q in s.letters)
        ]
        if not near:
            return None
        size = min(near, key=lambda s: abs(s.x - x) + abs(s.base - y))
        self.group.taken |= {id(q) for q in size.letters}
        return size.value


def sizes_in(group: Group) -> Iterator[Size]:
    """The words over a tab that can say how far a string is bent, or the bar moved."""
    row = group.row
    top = min(group.zones[0][0], row.lines[0]) - 2 * row.space
    for line in lines_in(group, top, row.lines[-1]):
        for found in SIZE.finditer(line.text):
            sign, whole, part, full = found.groups()
            letters = line.part(*found.span())
            if letters and (whole or part or full):
                value = FULL if full else FULL * int(whole or 0) + PARTS[part or ""]
                value = -value if sign in ("-", "−") else value
                yield Size(value, (letters[0].x0 + letters[-1].x1) / 2, letters[0].base, letters)


def curve(heights: Sequence[int]) -> list[list[int]]:
    """Heights as points along the note: a bend takes the first half, one that comes back a third each."""
    if len(heights) == 1:
        return [[0, heights[0]], [60, heights[0]]]
    step = 60 // max(len(heights), 2)
    return [[step * i, height] for i, height in enumerate(heights)]
