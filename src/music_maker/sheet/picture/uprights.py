"""Upright strokes in a picture: stems, bar lines, the hooks of brackets, and the thick bars of repeats.

    strokes = uprights(ink.left, space)

A stroke is found where nothing touches it, as something thin that goes on up and down. From there it
is followed through what stands on it for as long as there is ink.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from .pixels import Piece, painted, pieces, runs, stretches
from .rows import Rows

# In staff spaces: the thickest thin stroke, and how much of a stroke must lie open.
THICKEST, OPEN = 0.26, 0.45
# How many pixels more than it is thick a stroke covers, when its edges are soft. Sharp ones cover two at most,
# and these are not all white.
SOFT = 1.7
# The shortest stroke that is kept.
SHORTEST = 0.9
# A thick bar of a repeat or an ending: how wide it is, and how high at least.
BAR, BAR_HIGH = (0.28, 0.95), 2.9
# How much of its sides something may touch. The heads of a chord stand as close, but they are round.
BESIDE = 0.3
# Round brackets one above the other look like one stroke: how far they reach, and how far they bend.
BENT = (0.3, 0.05)


@dataclass(frozen=True)
class Stroke:
    """An upright stroke in pixels. ``x`` is its middle."""

    x: float
    y0: float
    y1: float
    thick: float

    @property
    def long(self) -> float:
        return self.y1 - self.y0


def uprights(ink: np.ndarray, space: float, shortest: float = SHORTEST) -> list[Stroke]:
    """The thin upright strokes, from the left."""
    open_ = thin_upright(ink, space, min(OPEN, shortest))
    found: list[Stroke] = []
    seen = [measured(ink, piece, space) for piece in pieces(open_)]
    for stroke in sorted((s for s in seen if s), key=lambda s: -s.long):
        whole = followed(ink, stroke)
        same = (o for o in found if abs(o.x - whole.x) < max(1.5, 0.12 * space))
        within = any(o.y0 - 1 <= whole.y0 and whole.y1 <= o.y1 + 1 for o in same)
        if whole.long > shortest * space and not within and not is_bent(ink, whole, space):
            found.append(whole)
    return sorted(found, key=lambda s: (s.x, s.y0))


def thin_upright(ink: np.ndarray, space: float, open_: float) -> np.ndarray:
    """Only what is thin from left to right, and goes on up and down."""
    row, start, stop = runs((ink > 0.2).T)
    # Where the edges are soft, as in a picture that was made larger, a line covers more pixels and is as thick.
    before = np.vstack((np.zeros((1, ink.shape[0]), np.float32), np.cumsum(ink.T, 0, dtype=np.float32)))
    wide, thick = stop - start, before[stop, row] - before[start, row]
    soft = (wide - thick > SOFT) & (thick <= THICKEST * space + 0.5)
    thin = (wide <= THICKEST * space + 1) | soft
    kept = painted(ink.T.shape, row[thin], start[thin], stop[thin]).T
    high = max(4, round(open_ * space)) | 1
    return ndimage.binary_opening(kept, np.ones((high, 1), bool))


def measured(ink: np.ndarray, piece: Piece, space: float) -> Stroke | None:
    """The middle and the thickness of an open stretch, from how dark its columns are."""
    x0, x1 = max(0, piece.x0 - 1), min(ink.shape[1], piece.x1 + 1)
    across = np.median(ink[piece.y0 : piece.y1, x0:x1], 0)
    thick = float(across.sum())
    if not 0.05 * space < thick < THICKEST * space + 0.5:
        return None
    return Stroke(float((across * (np.arange(x0, x1) + 0.5)).sum()) / thick, piece.y0, piece.y1, thick)


def followed(ink: np.ndarray, stroke: Stroke) -> Stroke:
    """The stroke with the parts of it that something else stands on."""
    first = max(0, int(stroke.x - 0.5))
    column = ink[:, first : first + 2].max(1)
    gaps = np.flatnonzero(column < 0.4)
    before, after = gaps[gaps < stroke.y0 + 1], gaps[gaps > stroke.y1 - 2]
    y0 = int(before[-1]) + 1 if len(before) else 0
    y1 = int(after[0]) if len(after) else len(column)
    # The last pixel at each end is as dark as the stroke covers it.
    top = y0 - (column[y0 - 1] if y0 else 0) + (1 - min(1, column[y0]))
    bottom = y1 + (column[y1] if y1 < len(column) else 0) - (1 - min(1, column[y1 - 1]))
    return Stroke(stroke.x, float(top), float(bottom), stroke.thick)


def is_bent(ink: np.ndarray, stroke: Stroke, space: float) -> bool:
    """Is this a pile of round brackets? They stand so around the numbers of a chord that is held."""
    far = round(BENT[0] * space) + 1
    first = max(0, int(stroke.x) - far)
    rows = ink[int(stroke.y0) + 1 : int(stroke.y1) - 1, first : int(stroke.x) + far + 1]
    dark = rows.sum(1)
    # Only where it stands alone: nothing touches it, and no line was taken from it.
    alone = (dark > 0.6 * stroke.thick) & (dark < 1.4 * stroke.thick)
    if alone.sum() < 2 * space:
        return False
    middles = (rows[alone] * (np.arange(rows.shape[1]) + 0.5)).sum(1) / dark[alone]
    # A head at a stem moves the middle of a few rows, and a bend that of most.
    low, high = np.quantile(middles, (0.25, 0.75))
    return bool(high - low > max(0.8, BENT[1] * space))


def thick_bars(ink: np.ndarray, space: float, staves: Sequence[Rows]) -> Iterator[Stroke]:
    """The thick bars at repeats and endings, and in front of a system. They are taken from the ink.

    Letters of a title may be as thick and as high, but they stand on no staff.
    """
    column, start, stop = runs(ink > 0.5)
    high = stop - start >= BAR_HIGH * space
    tall = painted(ink.shape, column[high], start[high], stop[high])
    for piece in list(pieces(tall)):
        if not any(s.top < piece.y1 and piece.y0 < s.bottom for s in staves):
            continue
        rows = piece.mask.sum(1)
        # A stroke may stand against it, and a bow may cross it.
        for x0, x1 in stretches(piece.mask.mean(0) > 0.8):
            wide = x1 - x0
            left = piece.x0 + x0
            free = [
                min(
                    ((ink[piece.y0 : piece.y1, x] > 0.5).mean() for x in beside if 0 <= x < ink.shape[1]),
                    default=0,
                )
                for beside in (range(left - 3, left), range(left + wide, left + wide + 3))
            ]
            straight = max(free) < BESIDE
            if BAR[0] * space < wide < BAR[1] * space and np.median(rows) < 1.6 * BAR[1] * space and straight:
                y0, y1 = (float(v) for v in np.quantile(np.flatnonzero(piece.mask[:, x0:x1].all(1)), (0, 1)))
                yield Stroke(left + wide / 2, piece.y0 + y0, piece.y0 + y1 + 1, float(wide))
                ink[max(0, piece.y0 - 1) : piece.y1 + 1, max(0, left - 1) : left + wide + 1] = 0
