"""Drawn shapes as points: what a reader of pages takes from a file before anything has a name."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .page import Point

Box = tuple[float, float, float, float]  # left, top, right, bottom
Matrix = tuple[float, float, float, float, float, float]
Outline = tuple[np.ndarray, ...]  # closed lines
# Straight pieces that stand for one bent side.
PIECES = 8
# Height of a figure or capital in a font whose outlines are not in the file, in letter sizes.
CAPITAL = 0.72


@dataclass(frozen=True)
class Part:
    """What the pen draws without being lifted. ``bends`` is how many of its sides are bent."""

    points: tuple[Point, ...]
    bends: int
    closed: bool

    @property
    def sides(self) -> int:
        return len(self.points) if self.closed else len(self.points) - 1


@dataclass(frozen=True)
class Drawing:
    """Parts that were drawn in one go. ``thick`` is the width of the pen, 0 for a filled shape."""

    parts: tuple[Part, ...]
    thick: float = 0.0
    # Where two parts overlap there is a hole, whichever way round they are drawn.
    even_odd: bool = False

    @property
    def filled(self) -> bool:
        return not self.thick

    @cached_property
    def box(self) -> Box:
        return box(p for part in self.parts for p in part.points)


@dataclass(frozen=True)
class Glyph:
    """A letter as it is drawn: the shape of its font and the matrix that puts it on the page."""

    text: str | None  # None when the file gives no ordinary letter for it
    font: str
    bold: bool
    italic: bool
    outline: Outline  # in letter sizes, y upwards; empty when the file does not hold it
    matrix: Matrix
    advance: float

    @property
    def size(self) -> float:
        return math.hypot(self.matrix[2], self.matrix[3])

    @property
    def base(self) -> float:
        return self.matrix[5]

    @property
    def upright(self) -> bool:
        a, b, _, d, _, _ = self.matrix
        return a > 0 > d and abs(b) < 0.01 * a

    def on_page(self) -> Outline:
        a, b, c, d, e, f = self.matrix
        turn, move = np.array(((a, b), (c, d))), np.array((e, f))
        return tuple(p @ turn + move for p in self.outline)

    def box(self) -> Box:
        """From where the letter begins to where the next one does, as high as it is drawn."""
        low = min((float(p[:, 1].min()) for p in self.outline), default=0.0)
        high = max((float(p[:, 1].max()) for p in self.outline), default=CAPITAL)
        a, b, c, d, e, f = self.matrix
        return box((a * x + c * y + e, b * x + d * y + f) for x in (0, self.advance) for y in (low, high))


@dataclass(frozen=True)
class Drawn:
    """What is visible on a page, before anything has a name."""

    number: int
    width: float
    height: float
    drawings: list[Drawing]
    glyphs: list[Glyph]


def box(points: Iterable[Point]) -> Box:
    xs, ys = zip(*points, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def bend(a: Point, b: Point, c: Point, d: Point) -> list[Point]:
    """Points along a curve from ``a`` to ``d``, without ``a``."""
    points = []
    for i in range(1, PIECES + 1):
        t = i / PIECES
        w = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3)
        points.append(
            (
                w[0] * a[0] + w[1] * b[0] + w[2] * c[0] + w[3] * d[0],
                w[0] * a[1] + w[1] * b[1] + w[2] * c[1] + w[3] * d[1],
            )
        )
    return points


def part(points: Sequence[Point], bends: int, closed: bool) -> Part | None:
    """The part these points make, or None when they are all in one place.

    Points that do not change a straight side are left out, so that a beam has four corners
    whichever way its program draws it.
    """
    kept = [points[0]]
    for p in points[1:]:
        if distance(p, kept[-1]) > 0.001:
            kept.append(p)
    if len(kept) > 1 and distance(kept[0], kept[-1]) <= 0.001:
        kept.pop()
        closed = True
    if len(kept) < 2:
        return None
    if not bends:
        kept = corners(kept, closed)
    return Part(tuple(kept), bends, closed and len(kept) > 2)


def corners(points: list[Point], closed: bool) -> list[Point]:
    """The points where a line changes direction, and its ends when it is open."""
    kept: list[Point] = []
    n = len(points)
    for i, p in enumerate(points):
        before = kept[-1] if kept else points[-1]
        after = points[(i + 1) % n]
        end = not closed and i in (0, n - 1)
        if end or off_line(p, before, after) > 0.01:
            kept.append(p)
    return kept if len(kept) > 1 else [min(points), max(points)]


def off_line(p: Point, a: Point, b: Point) -> float:
    """How far a point is from the line between two others; from ``a`` when it is not between them."""
    length = distance(a, b)
    along = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length if length else -1
    if not 0 <= along <= length:
        return distance(p, a)
    return abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / length


def distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def area(points: Sequence[Point]) -> float:
    return (
        abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]], strict=True))) / 2
    )


def apart(parts: Sequence[Part]) -> list[tuple[Part, ...]]:
    """The parts in groups whose boxes do not touch, for signs drawn without lifting the pen."""
    waiting = sorted(((box(p.points), i) for i, p in enumerate(parts)), key=lambda q: (q[0][0], q[1]))
    done: list[tuple[Box, list[int]]] = []
    near: list[tuple[Box, list[int]]] = []  # groups that a later part can still touch
    for (x0, y0, x1, y1), i in waiting:
        done += [g for g in near if g[0][2] <= x0]
        near = [g for g in near if g[0][2] > x0]
        held = [i]
        # A group that grows may touch another one that it did not touch before.
        while hit := next((g for g in near if g[0][0] < x1 and g[0][1] < y1 and y0 < g[0][3]), None):
            near.remove(hit)
            (a, b, c, d), others = hit
            x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, c), max(y1, d)
            held += others
        near.append(((x0, y0, x1, y1), held))
    groups = sorted(sorted(held) for _, held in done + near)
    return [tuple(parts[i] for i in held) for held in groups]
