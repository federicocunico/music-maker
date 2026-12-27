"""The beams that join the stems of short notes: thick straight bars, level or a little sloping.

    beams = beams_of(ink, strokes, space)

Between two stems a beam is a piece of ink of the same height all along. The pieces that go on from
each other are one beam, and it ends at a stem at one side at least.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np

from .ink import Ink
from .pixels import Piece, painted, pieces, runs
from .uprights import Stroke

# In staff spaces: how thick a beam is, and how thin it may look where a staff line hides an edge of it.
THICK, HIDDEN = (0.31, 0.75), 0.2
# One between two small notes is thinner.
THICK_SMALL = 0.22
THICK_USUAL = 0.5
# How high two of them are with the space between them.
TWO = 1.1, 1.5
# The shortest piece beside a stem, and the shortest that is long enough to tell its slope.
SHORT, LONG = 0.5, 1.5
# How far its middle may be from a straight line, and how steep it may be.
BENT, STEEP = 0.07, 0.6
# A beam from stem to stem is longer than this. A shorter one lies this far from the next beam.
ALONE, NEXT = 1.45, (0.4, 1.05)
# How far a beam may end from its stem, and how far when it is dark up to there.
AT_STEM, MELTED = 0.2, 2.0
# The least from stem to stem. What is nearer is the side of a head.
CLOSEST = 1.1
# How far the middles of two beams are apart, and how far beyond its ends a beam is followed.
PITCH, FURTHER = 0.75, 6
# How far two pieces of one beam may be apart: a stem or two, or a head and its stem.
APART = 1.2


@dataclass(frozen=True)
class Beam:
    """A thick bar from x0 to x1. ``y0`` and ``y1`` are the middle of its two ends."""

    x0: float
    x1: float
    y0: float
    y1: float
    thick: float

    @property
    def slope(self) -> float:
        return (self.y1 - self.y0) / max(self.x1 - self.x0, 1e-6)

    def at(self, x: float) -> float:
        """The height of its middle here, also beyond its ends."""
        return self.y0 + (x - self.x0) * self.slope

    def corners(self) -> tuple[tuple[float, float], ...]:
        half = self.thick / 2
        return (
            (self.x0, self.y0 - half),
            (self.x1, self.y1 - half),
            (self.x1, self.y1 + half),
            (self.x0, self.y0 + half),
        )

    def covers(self, x: float, near: float) -> bool:
        return self.x0 - near < x < self.x1 + near


@dataclass(frozen=True)
class Bit(Beam):
    hidden: bool = False


def beams_of(ink: Ink, strokes: Sequence[Stroke], space: float) -> list[Beam]:
    bits = sorted(bits_of(ink, strokes, space), key=lambda b: b.x0)
    groups: list[list[Bit]] = []
    for bit in bits:
        group = next((g for g in groups if goes_on(g[-1], bit, space)), None)
        if group:
            group.append(bit)
        else:
            groups.append([bit])
    thick = np.median([b.thick for b in bits if not b.hidden] or [THICK_USUAL * space])
    seen = []
    for group in groups:
        hidden = any(b.hidden for b in group)
        beam = whole(group)
        seen.append(
            ended(ink, uncovered(ink, beam, float(thick)) if hidden else beam, strokes, space, hidden)
        )
    beams = held([beam for beam in seen if beam], space)
    return completed(ink, beams, strokes, space)


def uncovered(ink: Ink, beam: Beam, thick: float) -> Beam:
    """The whole of a beam of which a line of the staff hides one edge. All beams are equally thick."""
    lost = thick - beam.thick
    if lost < 1:
        return beam
    x = np.arange(int(beam.x0), int(beam.x1))
    rows = ink.known.shape[0] - 1
    sides = []
    for side in (-1, 1):
        edge = np.array([beam.at(v) + side * (beam.thick / 2 + 0.7) for v in x]).astype(int)
        sides.append(float((ink.known[np.clip(edge, 0, rows), x] < 1).mean()))
    if max(sides) < 0.5:
        return beam
    shift = lost / 2 * (-1 if sides[0] > sides[1] else 1)
    return replace(beam, y0=beam.y0 + shift, y1=beam.y1 + shift, thick=thick)


def completed(ink: Ink, beams: Sequence[Beam], strokes: Sequence[Stroke], space: float) -> list[Beam]:
    """With those that no piece showed, as they touch each other or are hidden by a line of the staff.

    Between two stems a beam goes on along the same line, or there is another one right over or under it.
    """
    found, waiting, step = list(beams), list(beams), PITCH * space
    while waiting:
        beam = waiting.pop()
        stems = sorted((s for s in strokes if touches(beam, s, space)), key=lambda s: s.x)
        for a, b in itertools.pairwise(stems):
            for shift in (-step, 0, step):
                next_ = replace(beam, x0=a.x, x1=b.x, y0=beam.at(a.x) + shift, y1=beam.at(b.x) + shift)
                if (
                    b.x - a.x > CLOSEST * space
                    and not known(next_, found, space)
                    and is_there(ink, next_, space, 0.6 if shift else 0.3)
                ):
                    found.append(next_)
                    waiting.append(next_)
    return found


def touches(beam: Beam, stem: Stroke, space: float) -> bool:
    """Does this stem reach the line of a beam, also beyond its ends?"""
    y = beam.at(stem.x)
    return beam.covers(stem.x, FURTHER * space) and stem.y0 - space < y < stem.y1 + space


def known(beam: Beam, others: Sequence[Beam], space: float) -> bool:
    x = (beam.x0 + beam.x1) / 2
    return any(o.covers(x, 0) and abs(o.at(x) - beam.at(x)) < 0.4 * space for o in others)


def is_there(ink: Ink, beam: Beam, space: float, least: float) -> bool:
    """Is it dark all along, as far as anything can be seen? That must be this share of it at least."""
    x = np.arange(int(beam.x0 + 2), int(beam.x1 - 1))
    if len(x) < 3:
        return False
    rows = (np.array([beam.at(v + 0.5) for v in x]) + np.array([-0.16, 0, 0.16])[:, None] * space).astype(int)
    rows = np.clip(rows, 0, ink.left.shape[0] - 1)
    seen = ink.known[rows, x] > 0.5
    dark = (ink.left[rows, x] > 0.6) | ~seen
    return bool(seen.any(0).mean() > least and dark.all(0).mean() > 0.95)


def held(beams: Sequence[Beam], space: float) -> list[Beam]:
    """Without the short ones that stand alone. A stem has half a beam only beside a whole one."""
    long = [b for b in beams if b.x1 - b.x0 > ALONE * space]

    def beside(beam: Beam) -> bool:
        x = (beam.x0 + beam.x1) / 2
        return any(
            o.covers(x, 0)
            and NEXT[0] * space < abs(o.at(x) - beam.at(x)) < NEXT[1] * space
            and abs(o.slope - beam.slope) < 0.2
            for o in long
        )

    kept = list(long)
    for beam in sorted(set(beams) - set(long), key=lambda b: b.x0):
        if beside(beam):
            kept.append(beam)
            long.append(beam)
    return kept


def bits_of(ink: Ink, strokes: Sequence[Stroke], space: float) -> Iterator[Bit]:
    """The straight pieces of even height between the upright strokes."""
    known = ink.known
    left = parted(ink, space)
    column, start, stop = runs(left > 0.4)
    high = stop - start
    last = left.shape[0] - 1
    hidden = np.min([known[np.clip(r, 0, last), column] for r in (start - 1, start, stop - 1, stop)], 0) < 1
    thin = np.where(hidden, HIDDEN, THICK_SMALL) * space
    fits = (high >= thin) & (high <= THICK[1] * space + 1)
    bars = painted(left.shape, column[fits], start[fits], stop[fits])
    for s in strokes:
        x0, x1 = int(s.x - s.thick / 2 + 0.2), int(np.ceil(s.x + s.thick / 2 - 0.2))
        bars[max(0, int(s.y0) - 1) : int(s.y1) + 2, x0 : max(x1, x0 + 1)] = False
    for piece in pieces(bars):
        if piece.wide >= SHORT * space and (bit := bit_of(ink, piece, space)):
            yield bit


def parted(ink: Ink, space: float) -> np.ndarray:
    """What is left on the page, with two beams apart where a line of the staff fills the space between them."""
    left = ink.left.copy()
    column, start, stop = runs(left > 0.4)
    high = stop - start
    two = (high > TWO[0] * space) & (high < TWO[1] * space)
    column, start, stop = column[two], start[two], stop[two]
    for line in ink.lines:
        end = line.first + len(line.rows)
        near = THICK[0] * space
        there = (start < line.first - near) & (stop > end + near) & (column >= line.x0) & (column < line.x1)
        left[line.first : end, column[there]] = 0
    return left


def bit_of(ink: Ink, piece: Piece, space: float) -> Bit | None:
    """The straight bar that this piece is, or nothing when it is round or uneven."""
    y0 = max(0, piece.y0 - 1)
    mask = np.pad(piece.mask, ((piece.y0 - y0, 1), (0, 0)))
    soft = mask | np.roll(mask, 1, 0) | np.roll(mask, -1, 0)
    dark = ink.left[y0 : piece.y1 + 1, piece.x0 : piece.x1] * soft[: ink.left.shape[0] - y0]
    thick = dark.sum(0)
    middle = (dark * (np.arange(len(dark)) + y0 + 0.5)[:, None]).sum(0) / thick
    x = np.arange(piece.wide) + piece.x0 + 0.5
    usual = float(np.median(thick))
    hidden = float((ink.known[piece.place] * piece.mask).sum()) < 0.9 * piece.mask.sum() or edge_hidden(
        ink, piece
    )
    even = np.abs(thick - usual) < (0.2 if hidden else 0.1) * space
    long = piece.wide > LONG * space
    enough = max((0.6 if long else 0.8) * piece.wide, 0.25 * space)
    if even.sum() < enough or usual < (HIDDEN if hidden else THICK_SMALL) * space:
        return None
    # A head is round where it ends.
    square = min(thick[:2].max(), thick[-2:].max()) > 0.75 * usual
    if not long and not square:
        return None
    slope, start = np.polyfit(x[even], middle[even], 1)
    off = np.quantile(np.abs(start + slope * x[even] - middle[even]), 0.9)
    if off > (2 if hidden else 1) * BENT * space or abs(slope) > STEEP:
        return None
    ends = x[0] - 0.5, x[-1] + 0.5
    return Bit(*ends, *(float(start + slope * e) for e in ends), usual, hidden)


def edge_hidden(ink: Ink, piece: Piece) -> bool:
    """Does its upper or lower edge lie under a staff line?"""
    rows = (slice(max(0, piece.y0 - 1), piece.y0 + 1), slice(piece.y1 - 1, piece.y1 + 1))
    return any((ink.known[r, piece.x0 : piece.x1] < 1).mean() > 0.4 for r in rows)


def goes_on(first: Bit, second: Bit, space: float) -> bool:
    gap, middle = second.x0 - first.x1, (first.x1 + second.x0) / 2
    shorter = min(first.x1 - first.x0, second.x1 - second.x0)
    most = 0.35 * space if shorter < 0.7 * space else APART * space
    level = abs(first.at(middle) - second.at(middle)) < 0.13 * space
    return -1 < gap < most and level and abs(first.slope - second.slope) < 0.12 + 0.13 * space / shorter


def whole(group: Sequence[Bit]) -> Beam:
    x = np.array([v for b in group for v in (b.x0, b.x1)])
    y = np.array([v for b in group for v in (b.y0, b.y1)])
    slope, start = np.polyfit(x, y, 1)
    thick = max((b.thick for b in group if not b.hidden), default=max(b.thick for b in group))
    ends = float(x.min()), float(x.max())
    return Beam(*ends, *(float(start + slope * e) for e in ends), thick)


def ended(ink: Ink, beam: Beam, strokes: Sequence[Stroke], space: float, hidden: bool) -> Beam | None:
    """The beam up to the stems at its ends. One that touches no stem is something else."""
    ends = [stem_at(ink, beam, x, strokes, space) for x in (beam.x0, beam.x1)]
    # A bow along a line of the staff looks like a thin or a half hidden beam, but goes on beyond the stems.
    unlike = hidden or beam.thick < THICK[0] * space
    long = beam.x1 - beam.x0 > ALONE * space
    if ends == [None, None] or (None in ends and unlike and (long or not hidden)):
        return None
    x0 = ends[0].x - ends[0].thick / 2 if ends[0] else beam.x0
    x1 = ends[1].x + ends[1].thick / 2 if ends[1] else beam.x1
    thick = beam.thick if not hidden else max(beam.thick, 0.4 * space)
    return replace(beam, x0=x0, x1=x1, y0=beam.at(x0), y1=beam.at(x1), thick=thick)


def stem_at(ink: Ink, beam: Beam, x: float, strokes: Sequence[Stroke], space: float) -> Stroke | None:
    """The stem at an end of a beam. Beside a line of the staff two beams may seem to touch there."""
    y = beam.at(x)

    def reaches(stem: Stroke) -> bool:
        away = abs(stem.x - x) / space
        inside = (stem.x - x if x == beam.x0 else x - stem.x) / space
        if away > MELTED or inside > AT_STEM or not stem.y0 - space / 3 < y < stem.y1 + space / 3:
            return False
        between = np.arange(int(min(stem.x, x)), int(max(stem.x, x)) + 1)
        between = between[(between >= 0) & (between < ink.whole.shape[1])]
        rows = np.clip([int(beam.at(v + 0.5)) for v in between], 0, ink.whole.shape[0] - 1)
        return away < AT_STEM or bool((ink.whole[rows, between] > 0.6).all())

    return min(filter(reaches, strokes), key=lambda s: abs(s.x - x), default=None)


def hide(known: np.ndarray, beam: Beam, around: float = 0.6) -> None:
    """Mark the ink of a beam as not known: something else may lie under it."""
    for x in range(max(0, int(beam.x0)), min(known.shape[1], int(np.ceil(beam.x1)))):
        y = beam.at(x + 0.5)
        half = beam.thick / 2 + around
        known[max(0, int(y - half)) : int(np.ceil(y + half)), x] = 0
