"""Thin lines that are not upright: ties, slurs, slides, wedges, followed from column to column.

    lines = traces(ink, space)

Each is a middle and a thickness for every column that it passes. Something it crosses cuts it in
pieces. Two pieces are one line when one smooth curve runs through both and the hole between them
lies under what was taken away.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .ink import Ink
from .pixels import AROUND, Piece, painted, pieces, runs

# In staff spaces: how thick a line may be from top to bottom, and how short and how high a piece.
THICKEST, SHORTEST, HIGHEST = 0.4, 0.17, 3.4
# The widest hole, how far one piece may begin from where the other ends, and how far each may be from
# the curve through both.
HOLE, STEP, BENT = 6.7, 0.29, 0.1
# How much of a hole must lie under something, or within this distance of it.
HIDDEN, NEAR = 0.7, 0.2
# How much thicker a line may be in one column than in the one before.
JUMP = 0.07
# How far an end is followed where it gets too thin to be seen well.
FURTHER = 1.55


@dataclass(frozen=True)
class Trace:
    """A thin line: its middle and thickness at each x, from the left."""

    x: np.ndarray
    y: np.ndarray
    thick: np.ndarray

    @property
    def wide(self) -> float:
        return float(self.x[-1] - self.x[0])


class Tracer:
    def __init__(self, ink: Ink, space: float):
        self.space, left = space, ink.left
        column, start, stop = runs(left > 0.3)
        high = stop - start > THICKEST * space
        solid = painted(left.shape, column[high], start[high], stop[high])
        self.whole = ink.whole
        self.left, self.known, self.thin = left, ink.known, (left > 0.3) & ~solid
        seen = ink.known > 0.5
        self.hidden = ~seen | ((ink.clean > 0.3) & ~self.thin)
        self.dark = (ink.clean > 0.22) | ~seen
        self.fine = (left > 0.22) & ~solid & seen
        self.labels, count = ndimage.label(left > 0.3, AROUND)
        self.total = np.bincount(self.labels.ravel(), left.ravel(), count + 1)

    def traces(self) -> list[Trace]:
        parts = [part for piece in pieces(self.thin) for part in self.parts(piece)]
        return self.joined(sorted(parts, key=lambda t: t.x[0]))

    def parts(self, piece: Piece) -> list[Trace]:
        """The stretches of a piece that can be measured, as beside a line only a part of it is seen."""
        space = self.space
        if piece.wide < SHORTEST * space or piece.high > HIGHEST * space:
            return []
        dark = self.left[piece.place] * piece.mask
        count = piece.mask.sum(0)
        first = piece.mask.argmax(0)
        last = piece.high - 1 - piece.mask[::-1].argmax(0)
        if (count == 0).any() or np.percentile(last - first + 1, 85) > 1.17 * THICKEST * space:
            return []
        thick = dark.sum(0)
        y = (dark * (np.arange(piece.high) + 0.5)[:, None]).sum(0) / thick + piece.y0
        x = np.arange(piece.x0, piece.x1)
        rows = self.known.shape[0]
        over = self.known[np.maximum(first + piece.y0 - 1, 0), x] > 0.5
        under = self.known[np.minimum(last + piece.y0 + 1, rows - 1), x] > 0.5
        sure = over & under & (last - first < count + 1)
        self.hidden[piece.place] |= piece.mask & ~sure  # another line may go through what is cut by a line
        # Where it is suddenly thicker, something else touches it.
        jumps = np.abs(np.diff(thick)) > JUMP * space + 0.8
        cuts = np.flatnonzero((np.diff(sure.astype(int)) != 0) | jumps) + 1
        return [
            Trace(x[part] + 0.5, y[part], thick[part])
            for part in np.split(np.arange(piece.wide), cuts)
            if sure[part[0]] and len(part) > 1
        ]

    def filled(self, trace: Trace) -> tuple[Trace, frozenset[int]]:
        """The line with what is seen of it in its holes, and the pieces of ink that it runs through.

        Along a line of the staff only one side of it is seen, which is enough to tell its shape.
        """
        rows, columns = self.left.shape
        x = np.arange(int(trace.x[0]), int(trace.x[-1]) + 1)
        x = x[(x >= 0) & (x < columns)]
        curve = np.polyfit(trace.x - trace.x[0], trace.y, min(2, len(trace.x) - 1))
        hole = np.min(np.abs(x[:, None] + 0.5 - trace.x[None]), 1) > 1
        y = np.interp(x + 0.5, trace.x, trace.y)
        y[hole] = np.polyval(curve, x[hole] + 0.5 - trace.x[0])
        half = max(2, round(0.25 * self.space))
        row = np.clip(y.astype(int) + np.arange(-half, half + 1)[:, None], 0, rows - 1)
        ink = self.left[row, x] * self.thin[row, x]
        thick = ink.sum(0)
        seen = thick > 0.3
        y[hole & seen] = ((ink * (row + 0.5)).sum(0) / np.maximum(thick, 1e-6))[hole & seen]
        kept = ~hole | seen
        touched = np.unique(self.labels[row, x])
        return Trace(x[kept] + 0.5, y[kept], thick[kept]), frozenset(touched[touched > 0].tolist())

    def ink_of(self, touched: Iterable[int]) -> float:
        """How much ink these pieces hold in all."""
        return float(sum(self.total[i] for i in touched))

    def thickness(self, trace: Trace) -> float | None:
        """How thick a line is, from where all of it can be seen, and None when that is nowhere."""
        rows, columns = self.known.shape
        half = max(2, round(0.2 * self.space))
        row = np.clip(trace.y.astype(int) + np.arange(-half, half + 1)[:, None], 0, rows - 1)
        seen = self.known[row, np.clip(trace.x.astype(int), 0, columns - 1)].min(0) > 0.5
        return float(np.median(trace.thick[seen])) if seen.any() else None

    # Pieces of one line

    def joined(self, parts: Sequence[Trace]) -> list[Trace]:
        """The best pair is joined first, and what it makes is compared with the others again."""
        alive = dict(enumerate(parts))
        pairs: list[tuple[float, int, int]] = []
        for i, first in alive.items():
            for j in range(i + 1, len(parts)):
                if parts[j].x[0] - first.x[-1] > HOLE * self.space:
                    break
                self.push(pairs, i, first, j, parts[j])
        heapq.heapify(pairs)
        new = len(parts)
        while pairs:
            _, i, j = heapq.heappop(pairs)
            if i not in alive or j not in alive:
                continue
            both = put_together(alive.pop(i), alive.pop(j))
            for k, other in alive.items():
                if other.x[0] > both.x[0]:
                    self.push(pairs, new, both, k, other)
                else:
                    self.push(pairs, k, other, new, both)
            alive[new] = both
            new += 1
        return list(alive.values())

    def push(self, pairs: list[tuple[float, int, int]], i: int, a: Trace, j: int, b: Trace) -> None:
        off = self.apart(a, b)
        if off is not None:
            heapq.heappush(pairs, (off, i, j))

    def apart(self, a: Trace, b: Trace) -> float | None:
        """How badly b goes on from a, or None when it does not."""
        space, hole = self.space, float(b.x[0] - a.x[-1])
        if not -0.28 * space <= hole <= HOLE * space or max(len(a.x), len(b.x)) < space / 3:
            return None
        if abs(b.y[0] - a.y[-1]) > STEP * space + 0.45 * hole:
            return None
        far = max(1.55 * space, hole)
        near_a, near_b = a.x > a.x[-1] - far, b.x < b.x[0] + far
        x, y = np.r_[a.x[near_a], b.x[near_b]], np.r_[a.y[near_a], b.y[near_b]]
        curve = np.polyfit(x - x.mean(), y, 2 if len(x) > 4 else 1)
        off = float(np.abs(np.polyval(curve, x - x.mean()) - y).max())
        if off > BENT * space:
            return None
        if hole > 0.25 * space:
            between = np.linspace(a.x[-1], b.x[0], int(hole) + 2)[1:-1]
            if self.along(self.hidden, between, np.polyval(curve, between - x.mean()), NEAR) < HIDDEN:
                return None
        return hole + 9 * off

    def along(self, picture: np.ndarray, x: np.ndarray, y: np.ndarray, around: float) -> float:
        """How much of this way is marked in a picture, within so many staff spaces."""
        rows, columns = picture.shape
        column = np.clip(x.astype(int), 0, columns - 1)
        steps = np.linspace(-around, around, 5) * self.space
        marked = [picture[np.clip((y + step).astype(int), 0, rows - 1), column] for step in steps]
        return float(np.max(marked, 0).mean())

    # Ends

    def extended(self, trace: Trace) -> Trace:
        """The line as far as there is ink on its way: at the ends of a bow it is hardly seen."""
        if trace.wide < 0.45 * self.space:
            return trace
        x, y = trace.x, trace.y
        for side in (1, -1):
            new = self.beyond(x, y, side)
            if len(new):
                x = np.r_[x, new[:, 0]] if side > 0 else np.r_[new[::-1, 0], x]
                y = np.r_[y, new[:, 1]] if side > 0 else np.r_[new[::-1, 1], y]
        thick = np.interp(x, trace.x, trace.thick)
        return Trace(x, y, thick)

    def beyond(self, x: np.ndarray, y: np.ndarray, side: int) -> np.ndarray:
        rows, columns = self.left.shape
        half = max(4, len(x) // 2)
        part = slice(-half, None) if side > 0 else slice(0, half)
        curve = np.polyfit(x[part] - x.mean(), y[part], 2)
        at, found, missed, good = float(x[-1] if side > 0 else x[0]), [], 0, 0
        while len(found) < FURTHER * self.space and len(found) - good < 0.55 * self.space:
            at += side
            high = float(np.polyval(curve, at - x.mean()))
            column, place = int(at), slice(int(high - 0.7), int(high + 0.7) + 1)
            if not 0 <= column < columns or not 1 <= high < rows - 1:
                break
            missed = 0 if self.dark[place, column].any() else missed + 1
            if missed > 0.13 * self.space:
                break
            found.append((at, high))
            if self.fine[place, column].any():
                good = len(found)
        return np.array(found[:good])


def put_together(a: Trace, b: Trace) -> Trace:
    after = b.x > a.x[-1]
    return Trace(np.r_[a.x, b.x[after]], np.r_[a.y, b.y[after]], np.r_[a.thick, b.thick[after]])
