"""Tell a tab of five lines from a staff: at its start the letters T, A and B stand over each other.

    staves = settled(dark, staves)

It matters early, because everything is measured in spaces of the staff, and the lines of a tab are
further apart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from .ink import Ink
from .look import TAB
from .outlines import Shapes, fonts
from .pixels import pieces
from .rows import Rows

# Staves whose lines are as far apart, within this share, are of one kind. So many of them are looked at.
SAME, LOOKED_AT = 0.08, 3
# The letters begin within this many line distances, and are together this much of the height of the tab.
WITHIN, HIGH = 5.0, (0.55, 1.1)
SIGN, WORST = "6stringTabClef", 0.25


def settled(dark: np.ndarray, staves: Sequence[Rows]) -> list[Rows]:
    """The same staves, with the tabs of five lines among them named."""
    found = list(staves)
    ink = None
    for i, staff in enumerate(found):
        if len(staff.ys) != 5 or staff.tab:
            continue
        same = [
            k for k, s in enumerate(found) if len(s.ys) == 5 and abs(s.gap - staff.gap) < SAME * staff.gap
        ]
        if same[0] == i:
            ink = ink or Ink(dark, staves, staff.gap)
            if any(says_tab(ink, found[k]) for k in same[:LOOKED_AT]):
                for k in same:
                    found[k] = replace(found[k], tab=True)
    return found


def says_tab(ink: Ink, staff: Rows) -> bool:
    """Is there the sign of a tab in one of the fonts, or are there three letters?"""
    for font in fonts():
        for space in staff.gap / TAB * np.array([0.88, 1, 1.12]):
            shapes = Shapes(font, float(space))
            if SIGN not in shapes:
                continue
            x0, y0, x1, y1 = shapes.boxes[SIGN]
            for x in np.arange(staff.x0, staff.x0 + 3 * space, space / 2):
                fit = shapes.settle(ink.clean, ink.known, SIGN, x, staff.middle - (y0 + y1) / 2 * space)
                if fit.error < WORST:
                    return True
    return has_three_letters(ink, staff)


def has_three_letters(ink: Ink, staff: Rows) -> bool:
    """Are there three letters of one size, one over the other?"""
    x0, y0 = max(0, int(staff.x0)), max(0, int(staff.top - staff.gap))
    strip = ink.clean[y0 : int(staff.bottom + staff.gap), x0 : int(staff.x0 + WITHIN * staff.gap)]
    # What goes on beyond the strip is the edge of something wider.
    whole_ones = (p for p in pieces(strip > 0.35) if p.x1 < strip.shape[1] and p.wide > 0.4 * staff.gap)
    letters = sorted((p for p in whole_ones if p.high > 0.5 * staff.gap), key=lambda p: p.y0)
    for top, middle, low in zip(letters, letters[1:], letters[2:], strict=False):
        highs = [p.high for p in (top, middle, low)]
        level = np.ptp([p.x0 + p.x1 for p in (top, middle, low)]) / 2 < 0.25 * staff.gap
        apart = top.y1 <= middle.y0 + 1 and middle.y1 <= low.y0 + 1
        whole = (low.y1 - top.y0) / (staff.bottom - staff.top)
        if level and apart and max(highs) < 1.25 * min(highs) and HIGH[0] < whole < HIGH[1]:
            return True
    return False
