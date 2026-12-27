"""Everything that was found on a page so far, in pixels, and the ink that is left.

The steps of this package each take one of these, look for one kind of thing, add it, and take its
ink away. Distances are in staff spaces of the signs (``space``), places on a staff in its own.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

import numpy as np

from ..shapes import Box
from .arrows import Arrow
from .beams import Beam
from .bows import Bow
from .digits import Figure, Write
from .free import Sign
from .ink import Ink
from .letters import Line
from .outlines import Shapes
from .pixels import Piece, pieces
from .rows import Rows
from .straight import Straight
from .uprights import Stroke

# A stroke that is longer than this, in staff spaces, is no part of a sign.
LONG = 3.3
# How far a stem may stand off its head: small heads keep the distance of large ones.
STANDS_OFF = 0.5


@dataclass
class Found:
    ink: Ink
    shapes: Shapes
    signs: list[Sign] = field(default_factory=list)
    strokes: list[Stroke] = field(default_factory=list)
    bars: list[Stroke] = field(default_factory=list)  # the thick ones
    braces: list[Box] = field(default_factory=list)
    long_rests: list[Box] = field(default_factory=list)  # of many bars
    beams: list[Beam] = field(default_factory=list)
    bows: list[Bow] = field(default_factory=list)
    arrows: list[Arrow] = field(default_factory=list)
    straight: list[Straight] = field(default_factory=list)
    brackets: list[np.ndarray] = field(default_factory=list)  # around heads, as points from top to bottom
    hooks: list[Stroke] = field(default_factory=list)  # at the ends of the straight lines
    figures: list[Figure] = field(default_factory=list)  # the numbers of the tabs
    lines: list[Line] = field(default_factory=list)  # of text
    write: Write | None = None  # how they are written
    tempo_notes: list[tuple[str, Box]] = field(default_factory=list)  # before an equals sign
    flagged: set[int] = field(default_factory=set)  # the strokes with a flag, by their number
    no_stems: set[int] = field(default_factory=set)  # those that are a part of a sign
    headed: set[int] = field(default_factory=set)  # and those with a head

    @property
    def space(self) -> float:
        return self.shapes.space

    @property
    def staves(self) -> list[Rows]:
        """The staves of notes."""
        return [s for s in self.ink.staves if not s.tab]

    @property
    def tabs(self) -> list[Rows]:
        return [s for s in self.ink.staves if s.tab]

    def add(self, sign: Sign) -> None:
        self.signs.append(sign)
        self.ink.erase(self.shapes, sign.name, sign.x, sign.y, sign.size)

    def add_line(self, line: Line) -> None:
        """Add a line of text. The dots that were found first are taken back when they are full stops."""
        stops = [s for s in self.signs if s.name == "augmentationDot" and line.has_stop(self.box(s))]
        self.signs = [s for s in self.signs if s not in stops]
        self.lines.append(line.with_stops([self.box(s) for s in stops]))
        for piece in line.pieces:
            self.ink.wipe(piece)
        self.wipe_dots(line)

    def wipe_dots(self, line: Line) -> None:
        """Take what is left between the letters: the dots of an i, and parts that a letter lost."""
        if line.upwards:
            return
        x0, x1 = (int(v) for v in (line.letters[0].x0 - 1, line.letters[-1].x1 + 2))
        y0, y1 = int(line.base - line.size), int(line.base + 0.3 * line.size)
        x0, y0 = max(0, x0), max(0, y0)
        for piece in pieces(self.ink.left[y0:y1, x0:x1] > 0.3):
            if piece.x0 and piece.y0 and piece.x1 < x1 - x0 and piece.y1 < y1 - y0:
                self.ink.wipe(Piece(piece.x0 + x0, piece.y0 + y0, piece.x1 + x0, piece.y1 + y0, piece.mask))

    def cover_stems(self) -> None:
        """Take the beams, and the strokes that are stems or as long as one, from the ink."""
        for beam in self.beams:
            x = np.arange(max(0, int(beam.x0 + 0.2)), int(np.ceil(beam.x1 - 0.2))) + 0.5
            middle = beam.y0 + (x - beam.x0) * beam.slope
            half = beam.thick / 2 + 0.7
            self.ink.cover(x[0] - 0.5, x[-1] + 0.5, middle - half, middle + half)
        for i, stroke in enumerate(self.strokes):
            if self.is_stem(i):
                half = stroke.thick / 2 + 0.2
                self.ink.cover(stroke.x - half, stroke.x + half, stroke.y0 - 1, stroke.y1 + 1)

    def is_stem(self, i: int) -> bool:
        """Is this stroke a stem, or as long as one? A shorter one may be part of a sign or a letter."""
        stroke = self.strokes[i]
        return i not in self.no_stems and (
            i in self.flagged
            or i in self.headed
            or (
                (stroke.long > LONG * self.space or self.beamed(stroke, 0.2 * self.space))
                and not self.in_flag(stroke)
            )
        )

    def in_flag(self, stroke: Stroke) -> bool:
        """Is this the outer edge of a flag, which may look like a stroke of its own?"""
        for flag in self.named("flag"):
            x0, y0, x1, y1 = self.box(flag)
            shared = min(y1, stroke.y1) - max(y0, stroke.y0)
            if x0 + 0.3 * self.space < stroke.x < x1 + 1 and shared > 0.6 * stroke.long:
                return True
        return False

    def has_stem(self, sign: Sign) -> bool:
        """Does a stem touch this head?"""
        x0, y0, x1, y1 = self.box(sign)
        y, space = (y0 + y1) / 2, self.space
        return any(
            s.y0 - 0.7 * space < y < s.y1 + 0.7 * space
            and min(abs(s.x - x0), abs(s.x - x1)) < STANDS_OFF * space
            for i, s in enumerate(self.strokes)
            if x0 - space < s.x < x1 + space and self.is_stem(i)
        )

    def on_drums(self, sign: Sign) -> bool:
        """Is this at a staff of drums, where nothing is raised or lowered?"""
        x0, y0, _, y1 = self.box(sign)
        near = self.nearest(x0, y0, y1)
        if not near:
            return False
        return any(near[0].away((a + b) / 2) == 0 for _, a, _, b in map(self.box, self.named("unpitched")))

    def is_before_head(self, sign: Sign) -> bool:
        """Does a head follow at the same height, as after an accidental?"""
        _, y0, x1, y1 = self.box(sign)
        for head in self.named("notehead"):
            left, top, _, bottom = self.box(head)
            if -0.1 * self.space < left - x1 < self.space and abs(top + bottom - y0 - y1) < 0.6 * self.space:
                return True
        return False

    def beamed(self, stroke: Stroke, near: float) -> bool:
        return any(
            b.covers(stroke.x, near) and stroke.y0 - near < b.at(stroke.x) < stroke.y1 + near
            for b in self.beams
        )

    def box(self, sign: Sign) -> Box:
        return self.shapes.box(sign.name, sign.x, sign.y, sign.size)

    def named(self, *starts: str) -> Iterator[Sign]:
        """The signs whose names begin like this."""
        return (sign for sign in self.signs if sign.name.startswith(starts))

    def nearest(self, x: float, y0: float, y1: float, staves: Iterable[Rows] | None = None) -> list[Rows]:
        """The staves over and under a place, the nearest first."""
        there = [s for s in (self.ink.staves if staves is None else staves) if s.spans(x, self.space)]
        return sorted(there, key=lambda s: (max(s.top - y1, y0 - s.bottom, 0), abs((y0 + y1) / 2 - s.middle)))


class Mass:
    """How much ink there is in any box, asked thousands of times."""

    def __init__(self, ink: np.ndarray):
        self.sums = np.pad(np.cumsum(np.cumsum(ink, 0, dtype=np.float64), 1), ((1, 0), (1, 0)))

    def __call__(self, x0: float, y0: float, x1: float, y1: float) -> float:
        high, wide = self.sums.shape
        left, right = min(max(int(x0), 0), wide - 1), min(max(int(x1), 0), wide - 1)
        top, bottom = min(max(int(y0), 0), high - 1), min(max(int(y1), 0), high - 1)
        if right <= left or bottom <= top:
            return 0.0
        return float(
            self.sums[bottom, right] - self.sums[top, right] - self.sums[bottom, left] + self.sums[top, left]
        )
