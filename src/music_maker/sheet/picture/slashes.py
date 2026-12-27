"""The slash through the stem of a grace note. It crosses flags and beams, so it is taken away before them.

add_slashes(found)
"""

from __future__ import annotations

import numpy as np

from .found import Found, Mass
from .free import Sign
from .uprights import Stroke

NAME = "graceNoteSlashStemUp"
SIZES = 1.0, 0.75
# The stem of a grace note is at most this long, in staff spaces.
LONGEST = 4.0
# Where the left end of the slash is beside the stem, and its lower end under the top of the stem.
LEFT, UNDER = np.arange(-0.95, -0.4, 0.1), np.arange(0.6, 2.8, 0.12)
# How much ink there must be beside the stem before a slash is looked for, in square spaces.
INK = 0.008
# How much of it may be missing. What there is too much hardly counts, as it crosses so much.
MISSING, EXTRA = 0.12, 0.03


def add_slashes(found: Found) -> None:
    if NAME not in found.shapes:
        return
    mass = Mass(found.ink.left)
    for stem in found.strokes:
        if stem.long < LONGEST * found.space and (sign := slash_at(found, mass, stem)):
            found.add(sign)


def slash_at(found: Found, mass: Mass, stem: Stroke) -> Sign | None:
    space, ink, shapes = found.space, found.ink, found.shapes
    # The head is on this side too, further down.
    foot = min(stem.y0 + 2.8 * space, stem.y1 - 0.9 * space)
    if mass(stem.x - 0.7 * space, stem.y0 - 0.6 * space, stem.x - 0.2 * space, foot) < INK * space**2:
        return None
    best: Sign | None = None
    for size in SIZES:
        fits = [
            shapes.fit(ink.left, ink.known, NAME, stem.x + x * size * space, stem.y0 + y * space, size, EXTRA)
            for x in LEFT
            for y in UNDER
        ]
        for rough in sorted(fits)[:3]:
            fit = shapes.settle(ink.left, ink.known, NAME, rough.x, rough.y, size, EXTRA)
            sign = Sign(NAME, fit.x, fit.y, size, fit.error)
            if (
                fit.missing < MISSING
                and (best is None or fit.error < best.error)
                and begins_free(found, sign)
            ):
                best = sign
    return best


def begins_free(found: Found, sign: Sign) -> bool:
    """Is it white on both sides of its left end? A head or a beam would hold all of it as well."""
    x0, y0, x1, y1 = found.box(sign)
    ink, beside, pale = found.ink.whole, 0.24 * sign.size * found.space, []
    for along in (0.08, 0.2):
        x, y = x0 + along * (x1 - x0), y1 + along * (y0 - y1)
        for side in (-1, 1):
            row, column = int(y + side * 0.78 * beside), int(x + side * 0.62 * beside)
            pale.append(0 <= row < ink.shape[0] and 0 <= column < ink.shape[1] and ink[row, column] < 0.4)
    return sum(pale) >= 3
