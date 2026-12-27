"""Arrows over a tab: a small triangle, and the thin line that ends in it.

    for arrow in arrows(found): ...

The triangle is found first, as it is the blackest thing there. From it the line is followed back
step by step, always to where most ink is in front.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .free import Sign
from .ink import Ink
from .outlines import Shapes
from .pixels import pieces

NAMES = "arrowheadBlackUp", "arrowheadBlackDown"
SIZES = 0.8, 0.88, 0.96, 1.05
# How black the middle of a triangle is, in staff spaces, and how badly the whole may fit.
SOLID, WORST = 0.3, 0.2
# How far each step goes, how far it may turn, in degrees, and how far a line may be hidden.
STEP, TURN, HIDDEN = 0.2, 40, 1.0
# A line is at least this long and at most this thick.
SHORTEST, THICKEST = 0.7, 0.3


@dataclass(frozen=True)
class Arrow:
    """Its triangle, and the points of its line from where it begins to the point of the triangle."""

    head: Sign
    line: np.ndarray

    @property
    def straight(self) -> bool:
        """Then it is an upright stroke like others."""
        return float(np.ptp(self.line[:, 0])) < 2


def arrows(ink: Ink, shapes: Shapes, space: float) -> Iterator[Arrow]:
    """The arrows over and on the tabs."""
    heads = list(triangles(ink, shapes, space))
    without = ink.left.copy()
    for head in heads:  # a line may begin at the triangle of another one
        x0, y0, x1, y1 = (round(v) for v in shapes.box(head.name, head.x, head.y, head.size))
        without[max(0, y0) : y1, max(0, x0) : x1] = 0
    for head in heads:
        if arrow := followed(without, ink.known, shapes, head):
            yield arrow


def triangles(ink: Ink, shapes: Shapes, space: float) -> Iterator[Sign]:
    names = [n for n in NAMES if n in shapes]
    for tab in (s for s in ink.staves if s.tab):
        others = [s for s in ink.staves if s.bottom < tab.top and s.x0 < tab.x1 and tab.x0 < s.x1]
        y0 = int(max([0, tab.top - 9 * tab.gap, *(s.bottom + 0.3 * s.gap for s in others)]))
        x0, x1 = max(0, int(tab.x0)), int(tab.x1 + space)
        part = ink.left[y0 : int(tab.bottom + tab.gap), x0:x1]
        solid = ndimage.binary_erosion(part > 0.5, np.ones((max(3, round(SOLID * space)),) * 2, bool))
        for blot in pieces(solid):
            if max(blot.wide, blot.high) < space:
                x, y = x0 + (blot.x0 + blot.x1) / 2, y0 + (blot.y0 + blot.y1) / 2
                if head := head_at(ink, shapes, names, x, y):
                    yield head


def head_at(ink: Ink, shapes: Shapes, names: list[str], x: float, y: float) -> Sign | None:
    """The triangle around this place."""
    best = None
    for name in names:
        for size in SIZES:
            a, b, c, d = shapes.box(name, 0, 0, size)
            # The blackest place of a triangle is nearer to its base than to its point.
            down = (0.62 if name.endswith("Up") else 0.38) * (d - b) + b
            fit = shapes.settle(ink.left, ink.known, name, x - (a + c) / 2, y - down, size, 0.5, 1.0)
            fit = shapes.settle(ink.left, ink.known, name, fit.x, fit.y, size, 0.5)
            if fit.error < WORST and (best is None or fit.error < best.error):
                best = Sign(name, fit.x, fit.y, size, fit.error)
    return best


def followed(left: np.ndarray, known: np.ndarray, shapes: Shapes, head: Sign) -> Arrow | None:
    """The arrow of a triangle, when a line leads to it."""
    x0, y0, x1, y1 = shapes.box(head.name, head.x, head.y, head.size)
    up = head.name.endswith("Up")
    at, way = np.array([(x0 + x1) / 2, y1 + 0.5 if up else y0 - 0.5]), np.array([0.0, 1.0 if up else -1.0])
    line = Follower(left, known, shapes.space).follow(at, way)[::-1]
    long = float(np.hypot(*np.diff(line, axis=0).T).sum()) if len(line) > 1 else 0
    enough = long > SHORTEST * shapes.space and is_thin(left, line, shapes.space)
    point = np.array([[(x0 + x1) / 2, y0 if up else y1]])
    return Arrow(head, np.concatenate([line, point])) if enough else None


class Follower:
    """Walks along a thin line, also where it passes under the lines of a tab."""

    def __init__(self, left: np.ndarray, known: np.ndarray, space: float):
        self.left, self.known, self.space = left, known, space
        self.step = max(2.0, STEP * space)
        self.turns = np.radians(np.arange(-TURN, TURN + 1, 8))

    def follow(self, at: np.ndarray, way: np.ndarray) -> np.ndarray:
        """The points from here to the end of the line."""
        points, hidden = [at], 0
        while len(points) < 400:
            turned = self.turned(at, way)
            if turned is not None:
                hidden = 0
                new = self.centred(at + turned * self.step, turned)
                # The next step goes on as the last two did together, for a line bends slowly.
                way = way + turned + (new - at) / np.hypot(*(new - at))
                way /= np.hypot(*way)
            elif hidden * self.step < HIDDEN * self.space and self.dark(at, way) is None:
                hidden += 1
                new = at + way * self.step
            else:
                break
            at = new
            points.append(at)
        return np.array(points[: len(points) - hidden])

    def turned(self, at: np.ndarray, way: np.ndarray) -> np.ndarray | None:
        """The way on which most ink is, near to this one, and None when there is none or it is hidden."""
        if self.dark(at, way) is None:
            return None
        x, y = way
        cos, sin = np.cos(self.turns), np.sin(self.turns)
        ways = np.stack([x * cos - y * sin, x * sin + y * cos], 1)
        dark = [(self.dark(at, w) or 0) - 0.05 * abs(t) for w, t in zip(ways, self.turns, strict=True)]
        best = int(np.argmax(dark))
        return ways[best] if dark[best] > 0.45 else None

    def dark(self, at: np.ndarray, way: np.ndarray) -> float | None:
        """How dark the next step this way is, and None when it cannot be seen."""
        ink, known = self.along(at + way * np.linspace(0.35, 1, 4)[:, None] * self.step)
        return float(ink.sum() / known.sum()) if known.sum() > 1.8 else None

    def centred(self, at: np.ndarray, way: np.ndarray) -> np.ndarray:
        """The middle of the line near here."""
        across = np.array([-way[1], way[0]])
        far = 0.15 * self.space
        steps = np.arange(-far, far + 0.1, 0.5)
        ink, known = self.along(at + steps[:, None] * across)
        if known.min() < 0.7 or ink.sum() < 0.5:
            return at
        return at + across * float((ink * steps).sum() / ink.sum())

    def along(self, places: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The ink at these places as far as it is known, and how well it is known."""
        x, y = places[:, 0] - 0.5, places[:, 1] - 0.5
        known = ndimage.map_coordinates(self.known, [y, x], order=1, mode="constant")
        return ndimage.map_coordinates(self.left, [y, x], order=1, mode="constant") * known, known


def is_thin(ink: np.ndarray, line: np.ndarray, space: float) -> bool:
    """Is it white on both sides of the line?"""
    ways = np.gradient(line, axis=0)
    aside = np.stack([-ways[:, 1], ways[:, 0]], 1) / np.maximum(np.hypot(*ways.T), 1e-6)[:, None]
    sides = [
        ndimage.map_coordinates(ink, (line + side * THICKEST * space * aside).T[::-1] - 0.5, order=1)
        for side in (-1, 1)
    ]
    return float(np.maximum(*sides).mean()) < 0.4
