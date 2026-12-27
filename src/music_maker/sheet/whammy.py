"""The whammy bar: thin sloping lines over a tab, with a size where they turn.

    read(group, spans)   how the bar moves, on each beat it moves in

``spans`` are the stretches that a label such as w/bar covers. Level dashes there hold the bar.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from itertools import pairwise

import numpy as np

from .beats import Beat, Group
from .bends import FULL, Size, sizes_in
from .page import Point, Slanted

# How long a line is at least, and how much it climbs, in spaces of the staves.
SHORTEST, FLATTEST = 0.6, 0.3
# How far the size may be from the place where the line turns.
SIZE_NEAR = 2.2
# A line turns at a beat when it does so within this distance of it.
AT_BEAT = 0.8
# Dashes are at most this long, and so many of them make a line.
DASH, DASHES = 0.6, 3


def read(group: Group, spans: Sequence[tuple[float, float]]) -> None:
    Bar(group, spans).read()


class Bar:
    def __init__(self, group: Group, spans: Sequence[tuple[float, float]]):
        self.group, self.spans, self.unit = group, spans, group.unit
        self.top, self.bottom = group.zones[0]
        self.sizes = list(sizes_in(group))
        self.zero = 0.0  # the height of the bar at rest
        self.whole = 0.0  # how high a whole step is drawn, from what is printed in this row

    def read(self) -> None:
        moved = set()
        for chain in self.chains():
            first = self.group.nearest(chain[0][0])
            heights = self.heights(chain)
            if first is None or abs(first.x - chain[0][0]) > 1.5 * self.unit or heights is None:
                continue
            if not self.is_covered(first.x) and None in heights:
                continue  # no size and no label: the wedge of getting louder, or something else
            if None in heights:
                self.group.doubts.append((first.x, "How far the bar moves here is not printed."))
                continue
            for beat, part in self.by_beat(chain, heights, first):
                moved.add(id(beat))
                beat.sign("bar", points(part))
        for beat in self.group.beats:
            if id(beat) not in moved and self.is_covered(beat.x):
                self.hold(beat.x)

    def by_beat(
        self, chain: Sequence[Point], heights: Sequence[int], nearest: Beat
    ) -> Iterator[tuple[Beat, list[int]]]:
        """What each beat has of a line that goes on over several, from where it starts to the next one.
        One that ends before a beat begins belongs to the ``nearest``."""
        first, last, near = chain[0][0], chain[-1][0], AT_BEAT * self.unit
        turns = [x for x, _ in chain]
        beats = [b for b in self.group.beats if first - 1.5 * self.unit < b.x < last - near] or [nearest]
        starts = [first, *(b.x for b in beats[1:]), last]
        for beat, (start, end) in zip(beats, pairwise(starts), strict=True):
            between = [h for x, h in zip(turns, heights, strict=True) if start + near < x < end - near]
            ends = [round(float(np.interp(self.turn_at(x, turns), turns, heights))) for x in (start, end)]
            if any((ends[0], *between, ends[1])):
                yield beat, [ends[0], *between, ends[1]]

    def turn_at(self, x: float, turns: Sequence[float]) -> float:
        """The place where the line turns, for a beat that stands right there."""
        nearest = min(turns, key=lambda turn: abs(turn - x))
        return nearest if abs(nearest - x) < AT_BEAT * self.unit else x

    def is_covered(self, x: float) -> bool:
        return any(a - 0.5 * self.unit < x < b + 0.35 * self.unit for a, b in self.spans)

    def chains(self) -> list[list[Point]]:
        """Lines that follow each other, as the points where they turn."""
        lines = sorted((s for s in self.group.page.slanted if self.is_part(s)), key=lambda s: s.x0)
        chains: list[list[Point]] = []
        for line in lines:
            near = 0.1 * self.unit
            for chain in chains:
                (x, y), start = chain[-1], (line.x0, line.y0)
                if abs(x - start[0]) < near and abs(y - start[1]) < near:
                    chain.append((line.x1, line.y1))
                    break
            else:
                chains.append([(line.x0, line.y0), (line.x1, line.y1)])
        return chains

    def is_bracket(self, line: Slanted) -> bool:
        """Half of the bracket of a tuplet, which slopes with its beam: behind its number it goes on."""
        for other in self.group.page.slanted:
            left, right = sorted((line, other), key=lambda s: s.x0)
            gap = right.x0 - left.x1
            if other is line or not 0.3 * self.unit < gap < 4 * self.unit:
                continue
            climb = (left.y1 - left.y0) / (left.x1 - left.x0)
            if abs(left.y1 + climb * gap - right.y0) < 0.15 * self.unit and any(
                left.x1 < size.x < right.x0 for size in self.sizes
            ):
                return True
        return False

    def is_part(self, line: Slanted) -> bool:
        row, unit = self.group.row, self.unit
        inside = self.top < min(line.y0, line.y1) and max(line.y0, line.y1) < self.bottom - 0.5 * unit
        large = line.x1 - line.x0 > SHORTEST * unit and abs(line.y1 - line.y0) > FLATTEST * unit
        free = row.x0 < line.x0 < row.x1 and id(line) not in self.group.taken
        return inside and large and free and not self.is_bracket(line)

    def heights(self, chain: Sequence[Point]) -> list[int | None] | None:
        """How far the bar has moved at each point. It starts at rest."""
        self.zero = chain[0][1]
        heights: list[int | None] = [0]
        for point in chain[1:]:
            up = self.zero - point[1]
            size = self.size_at(point)
            if abs(up) < 0.15 * self.unit:
                heights.append(0)
            elif size:
                self.whole = abs(up) / abs(size.value) * FULL
                self.group.taken |= {id(q) for q in size.letters}
                heights.append(size.value)
            else:
                heights.append(round(FULL * up / self.whole) if self.whole else None)
        return heights

    def size_at(self, point: Point) -> Size | None:
        near = [
            s
            for s in self.sizes
            if s.value
            and abs(s.x - point[0]) < SIZE_NEAR * self.unit
            and abs(s.base - point[1]) < 2 * self.unit
        ]
        return min(near, key=lambda s: abs(s.x - point[0]), default=None)

    def hold(self, x: float) -> None:
        """Level dashes keep the bar where they are drawn."""
        beats = [b for b in self.group.beats if b.x >= x]
        end = beats[1].x if len(beats) > 1 else self.group.row.x1
        dashes = [
            f.y
            for f in self.group.page.flats
            if x - 0.5 * self.unit < f.x0 < end
            and f.x1 - f.x0 < DASH * self.unit
            and self.top < f.y < self.bottom - 0.5 * self.unit
            and id(f) not in self.group.taken
        ]
        if len(dashes) < DASHES or not self.whole:
            self.group.doubts.append((x, "How far the bar moves here is not printed."))
            return
        height = round(FULL * (self.zero - sorted(dashes)[len(dashes) // 2]) / self.whole)
        beats[0].sign("bar", points([height]))


def points(heights: Sequence[int | None]) -> list[list[int]]:
    """Heights as points along the beat, as FORMATS.md has them."""
    if len(heights) == 1:
        return [[0, heights[0]], [60, heights[0]]]
    step = 30 if len(heights) < 4 else 60 // (len(heights) - 1)
    return [[step * i, height] for i, height in enumerate(heights)]
