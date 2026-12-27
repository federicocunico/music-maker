"""The number of a tuplet in the gap of its bracket, also where the lines of a staff cut it to pieces.

    add_tuplet_numbers(found)

Cut like that, a part of it would be taken for a dot. The two halves of the bracket tell where it stands.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from .found import Found
from .free import Sign
from .pixels import painted, pieces, runs

NUMBERS = tuple(f"{start}{n}" for start in ("timeSig", "tuplet") for n in range(2, 10))
# In staff spaces: the thickest line of a bracket, how long a half is at least, and how wide the gap is.
THICKEST, LONG, GAP = 0.3, 1.0, (1.0, 4.0)
# How far the middle of the number may be from the line, and how badly it may fit.
OFF, WORST = 0.5, 0.2
# How steep a bracket is at most, how far its line may bend, and how far its halves may miss each other.
STEEPEST, STRAIGHT, EVEN = 0.35, 0.05, 0.25


def add_tuplet_numbers(found: Found) -> None:
    for x, y in list(gaps(found)):
        fits = [fit for name in NUMBERS if name in found.shapes for fit in placed(found, name, x, y)]
        if fits and (best := min(fits, key=lambda sign: sign.error)).error < WORST:
            found.add(best)


def gaps(found: Found) -> Iterator[tuple[float, float]]:
    """The middle of each gap between two thin lines of which one goes on where the other ends."""
    space = found.space
    halves = sorted(lines(found), key=lambda half: half.x0)
    for i, left in enumerate(halves):
        for right in halves[i + 1 :]:
            x, wide = (left.x1 + right.x0) / 2, right.x0 - left.x1
            if wide > GAP[1] * space:
                break
            y = left.at(x), right.at(x)
            if wide > GAP[0] * space and abs(y[0] - y[1]) < EVEN * space:
                yield x, (y[0] + y[1]) / 2
                break


@dataclass(frozen=True)
class Half:
    x0: float
    x1: float
    slope: float
    start: float  # its height at x = 0

    def at(self, x: float) -> float:
        return self.start + self.slope * x


def lines(found: Found) -> Iterator[Half]:
    """Everything thin, long and straight that is nearly level."""
    ink, space = found.ink.left, found.space
    column, start, stop = runs(ink > 0.4)
    thin = stop - start <= THICKEST * space + 1
    for piece in pieces(painted(ink.shape, column[thin], start[thin], stop[thin])):
        if piece.wide < LONG * space:
            continue
        dark = ink[piece.place] * piece.mask
        x = np.arange(piece.x0, piece.x1) + 0.5
        y = (dark * (np.arange(piece.high) + piece.y0 + 0.5)[:, None]).sum(0) / dark.sum(0)
        slope, height = np.polyfit(x, y, 1)
        if abs(slope) < STEEPEST and np.abs(slope * x + height - y).max() < STRAIGHT * space + 0.3:
            yield Half(piece.x0, piece.x1, float(slope), float(height))


def placed(found: Found, name: str, x: float, y: float) -> Iterator[Sign]:
    """This number with its middle in the gap, at the height where it fits best."""
    space, ink = found.space, found.ink
    x0, y0, x1, y1 = (v * space for v in found.shapes.boxes[name])
    for off in np.arange(-OFF, OFF + 0.1, 0.25) * space:
        fit = found.shapes.settle(ink.left, ink.known, name, x - (x0 + x1) / 2, y + off - (y0 + y1) / 2)
        yield Sign(name, fit.x, fit.y, 1.0, fit.error)
