"""What holds the staves of a system together at their left: the thick bar of a bracket, and braces.

for box in braces(ink, space): ...
wipe_tips(ink, bars, space)
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from ..shapes import Box
from .ink import Ink
from .pixels import Piece, pieces
from .uprights import Stroke

# How far before the staves they stand, in staff spaces, and how near their right side comes to them.
BEFORE, NEAR = 5.0, 0.1
# The tip of a bracket is at most this large, and this near to its bar.
TIP, AT_BAR = 2.5, 0.15
# The left end of a brace is its middle, within this share of its height.
MIDDLE = 0.15


def braces(ink: Ink, space: float) -> Iterator[Box]:
    """The braces, each stretched to its staves, so that no outline is like it. They are taken away."""
    for piece, x0 in beside_staves(ink, space):
        box = (x0 + piece.x0, piece.y0, x0 + piece.x1, piece.y1)
        held = [s for s in ink.staves if box[1] < s.bottom - s.gap and s.top + s.gap < box[3]]
        if len(held) > 1 and piece.high > 2 * piece.wide and is_brace(piece):
            yield box
            ink.wipe(Piece(*box, piece.mask))


def is_brace(piece: Piece) -> bool:
    """Is only its middle at its left end, and only its ends at its right?"""
    rows = np.flatnonzero(piece.mask[:, : max(1, piece.wide // 10)].any(1))
    return bool(np.abs(rows - piece.high / 2).max() < MIDDLE * piece.high)


def wipe_tips(ink: Ink, bars: list[Stroke], space: float) -> None:
    """Take the tips of the brackets away. They say nothing that their bars do not."""
    for piece, x0 in beside_staves(ink, space, beyond=3 * space):
        x, top, bottom = x0 + piece.x0, piece.y0, piece.y1
        at_end = any(
            abs(x - bar.x - bar.thick / 2) < AT_BAR * space + 1
            and min(abs(bottom - bar.y0), abs(top - bar.y1)) < 0.6 * space
            for bar in bars
        )
        if at_end and max(piece.wide, piece.high) < TIP * space:
            ink.wipe(Piece(x, top, x0 + piece.x1, bottom, piece.mask))


def beside_staves(ink: Ink, space: float, beyond: float | None = None) -> Iterator[tuple[Piece, int]]:
    """What stands before the staves that begin at one place, and where the strip that it is in starts."""
    starts: list[float] = []
    for start in sorted(s.x0 for s in ink.staves):
        if not starts or start - starts[-1] > space:
            starts.append(start)
    for start in starts:
        x0, x1 = max(0, int(start - BEFORE * space)), int(start + (beyond or -NEAR * space))
        for piece in list(pieces(ink.left[:, x0:x1] > 0.35)):
            yield piece, x0
