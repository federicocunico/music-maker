"""Say no to a picture that would only be read wrongly: too small, tilted, or no clean export.

refuse_dark(pixels)       before anything else
refuse_pale(pixels)       as well
refuse_unclean(dark)      before anything is looked for
refuse_small(staves)      once the staves are known
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .look import TAB
from .pixels import Refused
from .rows import LEAST, Rows

# The picture is looked at in squares of so many pixels.
SQUARE = 16
# A square without ink has nothing darker than this, and its paper is clean when it is paler than that.
INK, CLEAN = 0.35, 0.02
# How many of the squares without ink may be unclean: a coloured box behind a title is no scan.
UNCLEAN = 0.25
# Of 255: most of a page is paper, and this is none.
DARK = 90
# The darkest ink against the paper: paler than this, half of it would be lost.
PALE = 0.65


def refuse_dark(pixels: np.ndarray) -> None:
    if np.median(pixels[::3, ::3]) < DARK:
        raise Refused("This picture is light on dark. Only dark notes on light paper can be read.")


def refuse_pale(pixels: np.ndarray) -> None:
    ink, paper = np.percentile(pixels[::2, ::2], (0.2, 90))
    if PALE * paper < ink < 0.98 * paper:
        raise Refused("The print in this picture is too pale to be read. Export it in black on white.")


def refuse_unclean(dark: np.ndarray) -> None:
    """A scan or a photograph has shades and spots where an export has white paper."""
    high, wide = (n // SQUARE * SQUARE for n in dark.shape)
    if not high or not wide:
        return
    squares = dark[:high, :wide].reshape(high // SQUARE, SQUARE, wide // SQUARE, SQUARE)
    empty = squares.max((1, 3)) < INK
    if empty.any() and (squares.mean((1, 3))[empty] > CLEAN).mean() > UNCLEAN:
        raise Refused(
            "The paper in this picture is shaded or has spots, as on a scan or a photo. "
            "Only a clean export of the program that wrote the sheet can be read."
        )


def refuse_small(staves: Sequence[Rows]) -> None:
    """With too few pixels from line to line the signs are blots."""
    gap = float(np.median([s.gap / TAB if s.tab else s.gap for s in staves]))
    if gap < LEAST:
        larger = int(np.ceil(1.5 * LEAST / gap * 10) / 10 * 100)
        raise Refused(
            f"This picture is too small: the lines of a staff are {gap:.1f} pixels apart, and {LEAST:.0f} are "
            f"needed. Export it at least {larger}% as large, for example at 200 dots per inch."
        )
