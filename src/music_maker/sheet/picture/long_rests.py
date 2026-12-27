"""Rests of many bars in a picture: a thick level bar on the middle of a staff, mostly with a short upright
stroke at each end.

    add_long_rests(found)   puts them in ``found.long_rests``, and takes them from the ink
"""

from __future__ import annotations

import numpy as np

from .found import Found
from .pixels import stretches
from .rows import Rows

# In staff spaces: how long the bar is at least, and how thick. A half rest is shorter.
SHORTEST, THICK = 2.6, (0.35, 1.4)
# How far the strokes at its ends go over and under it at most, and how much further on one side than on
# the other. The stems of a beam go one way, and far.
ENDS, EVEN = 1.6, 0.4
DARK = 0.5


def add_long_rests(found: Found) -> None:
    for staff in found.ink.staves:
        first = max(0, int(staff.x0))
        middle = found.ink.left[int(staff.middle - 1) : int(staff.middle) + 2, first : int(staff.x1) + 1]
        for start, stop in stretches(middle.min(0) > DARK):
            if stop - start > SHORTEST * found.space:
                add(found, staff, first + start, first + stop)


def add(found: Found, staff: Rows, x0: int, x1: int) -> None:
    space = found.space
    over, under = reach(found.ink.left[:, x0:x1] > DARK, int(staff.middle))
    # Something as thin as a stroke may stand anywhere, but on both sides alike.
    even = np.abs(over - under).max() < EVEN * space and max(over.max(), under.max()) < ENDS * space
    if even and THICK[0] * space < np.median(over + under) < THICK[1] * space:
        box = x0, staff.middle - over.max(), x1, staff.middle + under.max()
        found.long_rests.append(tuple(map(float, box)))
        found.ink.cover(x0 - 1, x1 + 1, box[1] - 1, box[3] + 1)


def reach(dark: np.ndarray, middle: int) -> tuple[np.ndarray, np.ndarray]:
    """How far the ink goes on in each column, up and down from the middle."""
    up, down = dark[middle::-1], dark[middle:]
    return tuple(np.where(side.all(0), len(side), side.argmin(0)) for side in (up, down))
