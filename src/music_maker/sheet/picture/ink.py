"""The ink of a page without the lines of its staves, so that what stands on them can be compared.

    ink = Ink(dark, staves, space)

``whole`` is the page as it is, ``clean`` the page without its lines, ``known`` says where that can be
trusted, and ``left`` is what nothing has explained yet: every sign that is found is taken from it.
Under a black line nobody can see whether something else was there. When it is dark on both sides
it is filled, but not known, and a comparison leaves it out.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .outlines import Shapes
from .pixels import AROUND, Piece, stretches
from .rows import Rows

# In staff spaces: half of the height that is looked at for a line, and how far from it is beside it.
HALF = 0.065
# A row of a line that is darker than this hides what lies under it.
HIDES = 0.55
# How far the edge of something can move to the side from over a line to under it, in staff spaces.
SLOPE = 0.8
# How many short lines there may be over or under a staff, and how many of them may be missing.
MOST_SHORT, MISSED = 9, 4
# How much of one may lie open: there is a note on it.
MOST_OPEN = 0.8


@dataclass(frozen=True)
class Level:
    """A line that was taken away: its middle, its ends, and how dark each of its rows is."""

    y: float
    x0: int
    x1: int
    first: int
    rows: np.ndarray


class Ink:
    def __init__(self, dark: np.ndarray, staves: Sequence[Rows], space: float):
        self.whole, self.space = dark, space
        self.staves = list(staves)
        self.clean = dark.copy()
        self.known = np.ones_like(dark)
        self.lines = [self.level(y, s.x0, s.x1) for s in self.staves for y in s.ys]
        self.short = [line for s in self.staves if not s.tab for line in self.short_lines(s)]
        for line in self.lines + self.short:
            self.remove(line, over=line in self.short)
        self.left = self.clean.copy()

    def erase(self, shapes: Shapes, name: str, x: float, y: float, size: float = 1) -> None:
        """Take a sign that was found from what is left, with its soft edges.

        Another one may begin at its edge, so what is there is not known any more.
        """
        sign, left, top = shapes.at(name, x, y, size)
        ink = np.pad(sign.ink, 1)
        wide, inner = ndimage.grey_dilation(ink, (3, 3)) > 0.25, ndimage.grey_erosion(ink, (3, 3)) > 0.9
        rows = np.arange(top - 1, top - 1 + wide.shape[0])
        columns = np.arange(left - 1, left - 1 + wide.shape[1])
        inside = np.ix_(
            (rows >= 0) & (rows < self.left.shape[0]), (columns >= 0) & (columns < self.left.shape[1])
        )
        place = np.ix_(rows[inside[0].ravel()], columns[inside[1].ravel()])
        self.known[place] *= ~(wide & ~inner)[inside] | (self.left[place] < 0.1)
        self.left[place] *= ~wide[inside]

    def cover(self, x0: float, x1: float, y0: np.ndarray | float, y1: np.ndarray | float) -> None:
        """Take a stroke or a beam from what is left. What may lie under it is not known."""
        columns = np.arange(
            max(0, int(x0 + 0.2)), min(self.left.shape[1], max(int(np.ceil(x1 - 0.2)), int(x0) + 1))
        )
        first = np.broadcast_to(np.maximum(np.floor(y0), 0).astype(int), columns.shape)
        last = np.broadcast_to(np.ceil(y1).astype(int), columns.shape)
        for x, top, bottom in zip(columns.tolist(), first.tolist(), last.tolist(), strict=True):
            self.left[top:bottom, x] = 0
            self.known[top:bottom, x] = 0

    def wipe(self, piece: Piece) -> None:
        """Take a whole piece from what is left, with its soft edges."""
        y0, x0 = max(0, piece.y0 - 1), max(0, piece.x0 - 1)
        place = slice(y0, piece.y1 + 1), slice(x0, piece.x1 + 1)
        mask = np.zeros(self.left[place].shape, bool)
        mask[piece.y0 - y0 : piece.y1 - y0, piece.x0 - x0 : piece.x1 - x0] = piece.mask
        around = ndimage.binary_dilation(mask, AROUND) & (self.left[place] < 0.35)
        self.left[place] *= ~(mask | around)

    def rub(self, points: np.ndarray, thick: float) -> None:
        """Take a thin line from what is left, along points that are close together."""
        half = thick / 2 + 1
        rows, columns = self.left.shape
        for x, y in points:
            top, left = max(0, int(y - half)), max(0, int(x - half))
            place = slice(top, min(rows, int(y + half) + 1)), slice(left, min(columns, int(x + half) + 1))
            self.known[place] *= self.left[place] < 0.1  # another line may cross it here
            self.left[place] = 0

    # The lines

    def level(self, y: float, x0: float, x1: float) -> Level:
        """A line of a staff, as dark as it is where nothing touches it."""
        half = max(HALF * self.space, 0.5)
        first, last = max(1, int(np.floor(y - half - 0.5))), int(np.ceil(y + half + 0.5))
        x0, x1 = int(x0), int(np.ceil(x1))
        around = self.whole[first - 1 : last + 1, x0:x1]
        bare = (around[0] < 0.06) & (around[-1] < 0.06) & (around[1:-1].max(0) > 0.2)
        rows = np.median(around[1:-1][:, bare], 1) if bare.sum() > 9 else np.ones(last - first)
        return Level(y, x0, x1, first, rows)

    def short_lines(self, staff: Rows) -> list[Level]:
        """The lines that go on over and under a staff where notes need them."""
        found = []
        for side, start in ((-1, staff.top), (1, staff.bottom)):
            missed = 0
            for step in range(1, 40):
                y = start + side * step * staff.gap
                if not 4 < y < self.whole.shape[0] - 5 or missed == MISSED or self.meets(staff, y, side):
                    break
                # They may be rounded to another pixel than the lines of the staff.
                lines = max((self.short_at(y + off, staff) for off in (0, -1, 1)), key=length)
                between = [start + side * nearer * staff.gap for nearer in range(1, step)]
                lines = [line for line in lines if self.goes_down(line, between)]
                missed = 0 if lines else missed + 1
                found += lines
        return found

    def meets(self, staff: Rows, y: float, side: int) -> bool:
        """Is this place at the next staff? The notes of one may stand nearer to the other."""
        near = staff.gap
        others = [s for s in self.staves if s is not staff and s.x0 < staff.x1 and staff.x0 < s.x1]
        if side > 0:
            return any(o.top > staff.bottom and y > o.top - near for o in others)
        return any(o.bottom < staff.top and y < o.bottom + near for o in others)

    def short_at(self, y: float, staff: Rows) -> list[Level]:
        space, own = self.space, next(line for line in self.lines if line.y in staff.ys)
        half = max(HALF * space, 0.5)
        first, last = max(1, int(np.floor(y - half - 0.5))), int(np.ceil(y + half + 0.5))
        x0 = max(0, int(staff.x0 - space / 3))
        around = self.whole[first - 1 : last + 1, x0 : int(staff.x1 + space / 3)]
        ink, usual = around[1:-1].sum(0), own.rows.sum()
        open_ = (around[0] < 0.12) & (around[-1] < 0.12) & (ink > 0.6 * usual) & (ink < 1.7 * usual)
        open_ = ndimage.binary_opening(open_, np.ones(max(2, round(0.18 * space))))
        # A head may cover most of it. Each of two notes side by side has its own.
        dark = around[1:-1].max(0) > 0.2
        found = []
        for start, stop in stretches(dark):
            seen = open_[start:stop]
            long = (stop - start) / space
            enough = 1.1 < long and seen.sum() > 0.25 * space and seen.mean() < MOST_OPEN
            ends = ((start, -1), (stop - 1, 1))
            # The lowest part of a bow goes on at both ends. At one end a bow may only touch the line.
            if enough and not all(self.goes_on(y, x0 + x, side, usual) for x, side in ends):
                rows = np.median(around[1:-1, start:stop][:, seen], 1)
                found.append(Level(y, x0 + start, x0 + stop, first, rows))
        return found

    def goes_down(self, line: Level, between: Sequence[float]) -> bool:
        """Are there all the others from here to the staff? Otherwise it is a part of a letter, or a bracket."""
        return all(
            (self.whole[int(y) - 1 : int(y) + 2, line.x0 : line.x1].max(0) > 0.3).mean() > 0.8
            for y in between
        )

    def goes_on(self, y: float, x: int, side: int, usual: float) -> bool:
        """Is there more of a thin line behind this end?"""
        near = round(0.25 * self.space)
        columns = np.clip(x + side * np.arange(2, 4 + round(0.1 * self.space)), 0, self.whole.shape[1] - 1)
        ink = self.whole[max(0, int(y) - near) : int(y) + near + 1, columns].sum(0)
        return bool(((ink > 0.4 * usual) & (ink < 2.2 * usual)).all())

    # What stands on them

    def remove(self, line: Level, over: bool) -> None:
        """Take a line away. A pale one is subtracted, and what lies under a black one is guessed."""
        height = len(line.rows)
        place = slice(line.first, line.first + height), slice(line.x0, line.x1)
        seen, new = self.clean[place].copy(), np.empty_like(self.clean[place])
        for i, own in enumerate(line.rows):
            new[i] = np.clip((seen[i] - own) / (1 - own), 0, 1) if 0.02 < own < HIDES else seen[i]
        above, below = self.clean[line.first - 1, place[1]], self.clean[line.first + height, place[1]]
        hiding = np.flatnonzero(line.rows >= HIDES)
        if len(hiding):
            first, last = int(hiding[0]), int(hiding[-1]) + 1
            here = seen[first:last].min(0) > 0.3  # the line may be left out around a number
            high = new[first - 1] if first else above
            low = new[last] if last < height else below
            guess = joined(high, low, last - first, SLOPE * self.space)
            new[first:last] = np.where(here, guess, seen[first:last])
            self.known[line.first + first : line.first + last, line.x0 : line.x1][:, here] = 0
        both = np.minimum(above, below)
        # Some programs draw these lines last, over the signs, and then a pale line hides as well.
        under = (both > (0.25 if over else 0.6)) & (seen.max(0) > 0.3) & (new < both)
        self.known[place][under] = 0
        self.clean[place] = np.where(under, np.maximum(new, 0.6 + 0.4 * both), new)


def length(lines: Sequence[Level]) -> int:
    return sum(line.x1 - line.x0 for line in lines)


def joined(above: np.ndarray, below: np.ndarray, rows: int, most: float) -> np.ndarray:
    """What probably lies between two rows: each dark stretch of the one runs over into that of the other."""
    found = np.zeros((rows, len(above)), above.dtype)
    upper, lower = stretches(above > 0.5), stretches(below > 0.5)
    best_down, best_up = nearest(upper, lower), nearest(lower, upper)
    for i, k in best_down.items():
        if best_up.get(k) != i:
            continue
        (a0, a1), (b0, b1) = upper[i], lower[k]
        if abs(a0 - b0) > most or abs(a1 - b1) > most:
            a0, b0 = (max(a0, b0),) * 2
            a1, b1 = (min(a1, b1),) * 2
        for row in range(rows):
            share = (row + 1) / (rows + 1)
            found[row, round(a0 + (b0 - a0) * share) : round(a1 + (b1 - a1) * share)] = 1
    return found


def nearest(from_: list[tuple[int, int]], to: list[tuple[int, int]]) -> dict[int, int]:
    """For each stretch the one of the other row that it shares most columns with, or touches."""
    found: dict[int, int] = {}
    start = 0
    for i, (a0, a1) in enumerate(from_):
        while start < len(to) and to[start][1] < a0:
            start += 1
        shared = -1
        k = start
        while k < len(to) and to[k][0] <= a1:
            common = min(a1, to[k][1]) - max(a0, to[k][0])
            if common > shared:
                shared, found[i] = common, k
            k += 1
    return found
