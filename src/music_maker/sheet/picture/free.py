"""Signs that touch nothing: pieces of ink that have the size of a sign and look like it.

    signs = free_signs(ink, shapes)

They are looked for first and taken away, so that the rest is easier to tell apart. A sign may also
touch only what is no ink any more: the lines of its staff.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

import numpy as np

from ..shapes import Box
from .ink import Ink
from .outlines import Fit, Shapes, largest_part
from .pixels import Piece, pieces
from .rows import Rows

# A sign has at most this share of its ink too much and too little, together.
WORST = 0.2
# A small one is found in other things more easily.
WORST_SMALL = 0.14
# These are like many other things, so they must fit better.
SIMPLE = (
    "accidentalDoubleSharp",
    "noteheadDiamondBlack",
    "noteheadDiamondWhite",
    "noteheadCircle",
    "restDouble",
)
# How far the box of a piece may be off that of a sign, in staff spaces; more where a line may have cut it.
OFF, CUT = 0.18, 0.36
# The signs that also come small, before a note or where a clef changes.
SMALL = ("notehead", "accidental", "gClef", "fClef", "cClef", "strings", "met", "note")
# Whole notes with their stems, as they are written before the number of a tempo.
TEMPO = ("met", "noteHalf", "noteQuarter", "note8", "note1")
SMALL_SIZES = (0.8, 0.75, 0.7)
# That note may be a letter of a text, and then it is smaller still.
SMALL_NOTES = (0.6, 0.53, 0.47)
# So far before a staff it may stand, in staff spaces, as the first one is often indented.
INDENTED = 6
# How black a rest that is a block must be: two bows that cross a bar line are not.
BLACK = 0.7


@dataclass(frozen=True)
class Sign:
    """A sign on the page. ``x`` and ``y`` are where its origin is, in pixels."""

    name: str
    x: float
    y: float
    size: float
    error: float


@dataclass(frozen=True)
class Candidate:
    name: str
    size: float
    box: Box  # of its largest piece, in pixels from its origin


def candidates(shapes: Shapes, names: Sequence[str]) -> list[Candidate]:
    found = []
    for name in names:
        if name in shapes:
            sizes = (1.0, *SMALL_SIZES) if name.startswith(SMALL) else (1.0,)
            sizes += SMALL_NOTES if name.startswith(TEMPO) else ()
            box = largest_part(shapes.home(name), name)
            found += [Candidate(name, z, tuple(v * z * shapes.space for v in box)) for z in sizes]
    return found


class FreeSigns:
    def __init__(self, ink: Ink, shapes: Shapes, names: Sequence[str]):
        self.ink, self.shapes, self.space = ink, shapes, shapes.space
        self.candidates = candidates(shapes, names)
        boxes = np.array([c.box for c in self.candidates])
        self.wide, self.high = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
        # The stem of a tempo's note is not equally long in all versions of a font.
        self.stemmed = np.array([c.name.startswith(TEMPO) for c in self.candidates])
        self.worst = np.array(
            [WORST_SMALL if c.size < 1 or c.name.startswith(SIMPLE) else WORST for c in self.candidates]
        )

    def find(self, staves: Sequence[Rows], equals: Sequence[Box] = ()) -> Iterator[Sign]:
        """The signs near these staves. A tempo is told by the equals signs, where these are known."""
        space = self.space
        for piece in pieces(self.ink.left > 0.35):
            if piece.wide < 0.4 * space or piece.high < 0.35 * space or piece.high > 9 * space:
                continue
            x, y = (piece.x0 + piece.x1) / 2, (piece.y0 + piece.y1) / 2
            near = [s for s in staves if s.away(y) < 10 * s.gap and s.spans(x, INDENTED * space)]
            if near and (sign := self.name(piece)):
                if not sign.name.startswith(TEMPO) and not any(s.spans(x, space) for s in near):
                    continue
                before = any(
                    -2 < x0 - piece.x1 < 1.5 * space and y0 < piece.y1 < y1 + space
                    for x0, y0, _, y1 in equals
                )
                if not sign.name.startswith(TEMPO) or before or self.over_staff(piece, staves):
                    yield sign

    def over_staff(self, piece: Piece, staves: Sequence[Rows]) -> bool:
        """Is this the note of a tempo? One of the music would have its head on the staff or on short lines."""
        x, foot = (piece.x0 + piece.x1) / 2, piece.y1
        if any(s.top < foot and piece.y0 < s.bottom for s in staves if s.spans(x, self.space)):
            return False
        far = min(s.away(foot) / s.gap for s in staves if s.spans(x, INDENTED * self.space))
        near = 1.2 * self.space
        lines = (n for n in self.ink.short if n.x0 - near < x < n.x1 + near and abs(n.y - foot) < near)
        return far > 1.7 and not any(lines)

    def name(self, piece: Piece) -> Sign | None:
        """The sign that this piece is most like, when it is enough like it."""
        space = self.space
        wide, high = self.wide - (piece.wide - 0.6), self.high - (piece.high - 0.6)
        off = np.where(self.stemmed | self.is_cut(piece), CUT, OFF)
        near = (np.abs(wide) < OFF * space) & (np.abs(high) < off * space)
        rough = sorted(
            ((*self.try_(piece, self.candidates[i]), i) for i in np.flatnonzero(near)), key=lambda r: r[0]
        )
        best: tuple[Fit, Candidate] | None = None
        for fit, i in rough[:4]:
            candidate = self.candidates[i]
            if fit.error > 2.5 * WORST:
                break
            fit = self.settle(candidate, fit)
            if fit.error < self.worst[i] and (best is None or fit < best[0]):
                best = fit, candidate
        if not best:
            return None
        fit, candidate = best
        if candidate.name in ("restWhole", "restHalf", "restDoubleWhole") and not self.is_black(piece):
            return None
        return Sign(candidate.name, fit.x, fit.y, candidate.size, fit.error)

    def is_cut(self, piece: Piece) -> bool:
        """An end of it may have gone with a line."""
        known = self.ink.known
        over = known[max(0, piece.y0 - 2) : piece.y0, piece.x0 : piece.x1]
        under = known[piece.y1 : piece.y1 + 2, piece.x0 : piece.x1]
        return bool((over < 1).any() or (under < 1).any())

    def is_black(self, piece: Piece) -> bool:
        return float((self.ink.left[piece.place] * piece.mask).sum()) > BLACK * piece.wide * piece.high

    def try_(self, piece: Piece, candidate: Candidate) -> tuple[Fit]:
        """The sign laid over the piece: in its middle, or on its upper or lower end when one is missing."""
        x0, y0, x1, y1 = candidate.box
        x = (piece.x0 + piece.x1) / 2 - (x0 + x1) / 2
        places = [(piece.y0 + piece.y1) / 2 - (y0 + y1) / 2]
        if abs(piece.high - (y1 - y0)) > 1:
            places += [piece.y0 - y0, piece.y1 - y1]
        ink = self.ink
        return (
            min(self.shapes.fit(ink.left, ink.known, candidate.name, x, y, candidate.size) for y in places),
        )

    def settle(self, candidate: Candidate, fit: Fit) -> Fit:
        ink = self.ink
        for step in (0.5, 0.25):
            fit = self.shapes.settle(
                ink.left, ink.known, candidate.name, fit.x, fit.y, candidate.size, step=step
            )
        return fit
