"""Straight thin lines that are no stems: tops of brackets, wedges, slides, dashes, and the hooks at their ends."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

import numpy as np
from scipy import ndimage

from .ink import Ink
from .pixels import Piece, pieces, stretches
from .traces import Trace, Tracer
from .uprights import Stroke

# In staff spaces: the shortest line that is followed, and the thickest.
SHORTEST, THICKEST = 0.55, 0.26
# How far a line may be from straight, besides half a pixel.
BENT = 0.045
# How much of the ink that hangs together with it a line must be.
ALONE = 0.5
# How far a line is followed at its ends.
FURTHER = 2.5
# The smallest gap in one line of two parts.
GAP = 0.12
# How far apart the ends of two lines may be that meet in a corner.
MEET = 0.3
# The largest piece of a line that is cut in several, and how much a slide goes to the right at least.
LARGEST_BIT, STEEPEST = 2.5, 0.3
# A line that rises less than this share of its length, and a pixel, is level.
LEVEL = 0.012
# A dash that touches nothing: how long, how thick, and how much of its box is black.
DASH, DASH_THICK, FULL = (0.18, 1.6), 0.24, 0.75
# A hook at the end of a line is this high, and stands this near to it.
HOOK, AT_END = (0.3, 4.2), 0.22


@dataclass(frozen=True)
class Straight:
    """A line from left to right, in pixels."""

    x0: float
    y0: float
    x1: float
    y1: float
    thick: float

    @property
    def level(self) -> bool:
        return abs(self.y1 - self.y0) < LEVEL * (self.x1 - self.x0) + 1

    @property
    def long(self) -> float:
        return float(np.hypot(self.x1 - self.x0, self.y1 - self.y0))

    @property
    def slope(self) -> float:
        return (self.y1 - self.y0) / max(self.x1 - self.x0, 1)


def straight_lines(tracer: Tracer, traces: Sequence[Trace]) -> tuple[list[Straight], list[Stroke]]:
    """The straight ones among these lines, with the hooks at their ends.

    A line that goes up and down in turns is several.
    """
    groups: list[tuple[set[int], list[Straight]]] = []
    for trace in traces:
        whole, touched = tracer.filled(trace)
        parts = [straight_of(part, tracer.space) for part in without_corners(whole, tracer.space)]
        lines = [line for line in parts if line]
        if not lines:
            continue
        pieces_, same = set(touched), []
        for group in groups:
            if group[0] & touched:
                pieces_ |= group[0]
                lines += group[1]
            else:
                same.append(group)
        groups = [*same, (pieces_, lines)]
    found: list[Straight] = []
    all_ends: list[Stroke] = []
    for touched, lines in groups:
        lines = [part for line in lines for part in without_gaps(tracer, prolonged(tracer, line))]
        ends = list(hooks(tracer.left, lines, tracer.space))
        # Parts of a letter or a sign may be straight as well, but not most of it.
        if sum(line.long * line.thick for line in [*lines, *ends]) > ALONE * tracer.ink_of(touched):
            found += lines
            all_ends += ends
    return found, all_ends


def without_gaps(tracer: Tracer, line: Straight) -> Iterator[Straight]:
    """The parts of a line between which it is white: a number may stand in the middle of a bracket."""
    x = np.arange(int(line.x0), max(int(np.ceil(line.x1)), int(line.x0) + 1))
    rows, columns = tracer.whole.shape
    y = line.y0 + (x + 0.5 - line.x0) * line.slope
    row = np.clip(y.astype(int) + np.array([-1, 0, 1])[:, None], 0, rows - 1)
    column = np.clip(x, 0, columns - 1)
    white = ndimage.binary_opening(
        tracer.whole[row, column].max(0) < 0.25, np.ones(max(2, round(GAP * tracer.space)))
    )
    if not white.any():
        yield line
        return
    own = tracer.left[row, column].max(0) > 0.3
    for start, stop in stretches(~white):
        if stop - start > SHORTEST * tracer.space and own[start:stop].mean() > 0.6:
            x0, x1 = float(x[start]), float(x[stop - 1] + 1)
            y0, y1 = (line.y0 + (v - line.x0) * line.slope for v in (x0, x1))
            yield replace(line, x0=x0, y0=float(y0), x1=x1, y1=float(y1))


def prolonged(tracer: Tracer, line: Straight) -> Straight:
    """The line as far as there is ink on its way, also behind a line of the staff."""
    way = np.array([line.x1 - line.x0, line.y1 - line.y0]) / max(line.long, 1)
    ends = []
    for end, side in (((line.x0, line.y0), -1), ((line.x1, line.y1), 1)):
        last = at = np.array(end)
        missed = 0
        for _ in range(int(FURTHER * tracer.space)):
            at = at + side * way
            row, column = int(at[1]), int(at[0])
            around = slice(max(0, row - 1), row + 2)
            if not (0 <= column < tracer.left.shape[1] and 0 < row < tracer.left.shape[0] - 1):
                break
            if tracer.left[around, column].max() > 0.3:
                last, missed = at, 0
            elif tracer.known[around, column].min() > 0.5:
                missed += 1
                if missed > 1:
                    break
        ends.append(last)
    (x0, y0), (x1, y1) = ends
    return Straight(float(x0), float(y0), float(x1), float(y1), line.thick)


def joined(lines: Iterable[Straight], space: float) -> list[Straight]:
    """The same lines, but two that meet in a corner end in the same place."""
    done: list[Straight] = []
    for line in sorted(lines, key=lambda line: (line.x0, -line.long)):
        if not any(is_part(line, other, space) for other in done):
            done.append(line)
    for i, left in enumerate(done):
        for k in range(i + 1, len(done)):
            right = done[k]
            apart = np.hypot(right.x0 - left.x1, right.y0 - left.y1)
            if apart > MEET * space or abs(left.slope - right.slope) < 0.05:
                continue
            x = right.x0 + (left.y1 + left.slope * (right.x0 - left.x1) - right.y0) / (
                right.slope - left.slope
            )
            y = right.y0 + right.slope * (x - right.x0)
            if max(abs(x - left.x1), abs(x - right.x0)) < MEET * space:
                left = done[i] = replace(left, x1=x, y1=y)
                done[k] = replace(right, x0=x, y0=y)
    return done


def is_part(line: Straight, other: Straight, space: float) -> bool:
    """Is this a line that was found twice?"""
    ends = ((line.x0, line.y0), (line.x1, line.y1))
    off = [abs(other.y0 + other.slope * (x - other.x0) - y) for x, y in ends]
    return line.x1 < other.x1 + 0.2 * space and max(off) < 0.15 * space + 1


def without_corners(line: Trace, space: float) -> Iterator[Trace]:
    """The parts of a line from corner to corner."""
    if len(line.x) < 3:
        return
    slope = (line.y[-1] - line.y[0]) / max(line.x[-1] - line.x[0], 1)
    off = np.abs(line.y - line.y[0] - slope * (line.x - line.x[0]))
    corner = int(off.argmax())
    bent = off[corner] > 2 * BENT * space + 1 and 2 < corner < len(line.x) - 3
    if not bent or not is_corner(line, corner):
        yield line
        return
    for part in (slice(None, corner + 1), slice(corner, None)):
        yield from without_corners(Trace(line.x[part], line.y[part], line.thick[part]), space)


def is_corner(line: Trace, at: int) -> bool:
    """Does the line turn right here, and not little by little on its whole way?"""
    parts = line.x[: at + 1], line.x[at:], line.y[: at + 1], line.y[at:]
    if min(len(parts[0]), len(parts[1])) < 6:
        return True
    left, right = (np.polyfit(x, y, 1)[0] for x, y in (parts[::2], parts[1::2]))
    near = max(4, min(len(parts[0]), len(parts[1])) // 3)
    before = np.polyfit(parts[0][-near:], parts[2][-near:], 1)[0]
    after = np.polyfit(parts[1][:near], parts[3][:near], 1)[0]
    return abs(after - before) > 0.6 * abs(right - left)


def straight_of(trace: Trace, space: float) -> Straight | None:
    """This line, when it is straight. Its ends may lie on something else, and do not count."""
    count = len(trace.x)
    if count < 3:
        return None
    middle = slice(count // 8, count - count // 8)
    slope, start = np.polyfit(trace.x[middle], trace.y[middle], 1)
    good = np.flatnonzero(np.abs(slope * trace.x + start - trace.y) < BENT * space + 0.5)
    long = float(trace.x[good[-1]] - trace.x[good[0]]) * float(np.hypot(1, slope)) if len(good) else 0
    if long < SHORTEST * space or len(good) < 0.95 * (good[-1] - good[0] + 1) or len(good) < 0.7 * count:
        return None
    thick = float(np.median(trace.thick)) / float(np.hypot(1, slope))
    if thick > THICKEST * space:
        return None
    x0, x1 = float(trace.x[good[0]]) - 0.5, float(trace.x[good[-1]]) + 0.5
    return Straight(x0, float(slope * x0 + start), x1, float(slope * x1 + start), thick)


def across_lines(ink: Ink, space: float) -> Iterator[tuple[Straight, list[Piece]]]:
    """Straight lines that a line of the staff cuts in short pieces: slides, mostly."""
    bits = [p for p in pieces(ink.left > 0.3) if max(p.wide, p.high) < LARGEST_BIT * space]
    pairs = []
    for line in ink.lines:
        first, last = line.first, line.first + len(line.rows)
        above = [b for b in bits if first - 1.5 <= b.y1 <= last and line.x0 < b.x0 < line.x1]
        below = [b for b in bits if first <= b.y0 <= last + 1.5 and line.x0 < b.x0 < line.x1]
        pairs += [(a, b) for a in above for b in below if apart(a, b) < 0.6 * space and a is not b]
    for group in [*groups_of(pairs), *([a, b] for a, b in pairs)]:
        free = all((ink.left[p.place] * p.mask).max() > 0.3 for p in group)
        if free and (line := line_through(ink.left, group, space)):
            yield line, group


def apart(a: Piece, b: Piece) -> int:
    return max(a.x0, b.x0) - min(a.x1, b.x1)


def groups_of(pairs: Iterable[tuple[Piece, Piece]]) -> list[list[Piece]]:
    """The pieces that hang together over these pairs."""
    groups: list[list[Piece]] = []
    for pair in pairs:
        same = [g for g in groups if any(p is q for p in g for q in pair)]
        new = [p for g in same for p in g]
        new += [q for q in pair if not any(p is q for p in new)]
        groups = [g for g in groups if not any(g is s for s in same)] + [new]
    return groups


def line_through(ink: np.ndarray, group: Sequence[Piece], space: float) -> Straight | None:
    """The straight thin line that all of these pieces are parts of."""
    clouds = [np.argwhere(p.mask) + (p.y0 + 0.5, p.x0 + 0.5) for p in group]
    at = np.concatenate(clouds)[:, ::-1]
    dark = np.concatenate([ink[p.place][p.mask] for p in group])
    middle = (at * dark[:, None]).sum(0) / dark.sum()
    _, _, ways = np.linalg.svd((at - middle) * np.sqrt(dark)[:, None], full_matrices=False)
    way = ways[0] * (1 if ways[0][0] > 0 else -1)
    along, across = (at - middle) @ way, (at - middle) @ np.array([-way[1], way[0]])
    long = float(np.ptp(along))
    if np.abs(across).max() > THICKEST / 2 * space + 0.8 or not SHORTEST * space < long or way[0] < STEEPEST:
        return None
    (x0, y0), (x1, y1) = middle + along.min() * way, middle + along.max() * way
    return Straight(float(x0), float(y0), float(x1), float(y1), min(float(dark.sum()) / long, 0.2 * space))


def dashes(ink: np.ndarray, space: float) -> Iterator[tuple[Straight, Piece]]:
    """Short level lines that touch nothing: the dashes behind a word, the last of them with its hook."""
    for piece in pieces(ink > 0.3):
        if not DASH[0] * space < piece.wide - 0.6 < DASH[1] * space or piece.high > DASH[1] * space:
            continue
        dark = ink[piece.place] * piece.mask
        level = np.flatnonzero(piece.mask.sum(1) > 0.8 * piece.wide)
        rows = np.arange(piece.high) + piece.y0 + 0.5
        if not len(level) or np.ptp(level) + 1 > DASH_THICK * space + 1:
            continue
        own = dark[level[0] : level[-1] + 1]
        beside = np.delete(dark, level, axis=0).sum(0)
        hooked = np.flatnonzero(beside > 0.3 * space)
        rest = float(beside.sum() - beside[hooked].sum())
        at_end = len(hooked) <= DASH_THICK * space + 1 and (
            not len(hooked) or hooked[0] == 0 or hooked[-1] == piece.wide - 1
        )
        if at_end and rest < (1 - FULL) * float(own.sum()) and piece.wide > 1.5 * len(level):
            y = float((own.sum(1) * rows[level[0] : level[-1] + 1]).sum() / own.sum())
            yield Straight(piece.x0, y, piece.x1, y, float(np.median(own.sum(0)))), piece


def hooks(ink: np.ndarray, lines: Iterable[Straight], space: float) -> Iterator[Stroke]:
    """The short strokes at the ends of these lines."""
    rows, columns = ink.shape
    for line in lines:
        for x, y in ((line.x0, line.y0), (line.x1, line.y1)):
            near = range(max(0, int(x - AT_END * space)), min(columns, int(x + AT_END * space) + 1))
            found = [stroke for at in near if (stroke := upright_at(ink, at, y, line.thick, rows))]
            best = max(found, key=lambda s: s.long, default=None)
            if best and HOOK[0] * space < best.long - line.thick and best.long < HOOK[1] * space:
                same = [s.x for s in found if s.long > 0.8 * best.long]
                yield Stroke(float(np.mean(same)), best.y0, best.y1, float(len(same)))


def upright_at(ink: np.ndarray, x: int, y: float, thick: float, rows: int) -> Stroke | None:
    """How far it is dark over and under the end of a line."""
    start = min(max(int(y), 0), rows - 1)
    column = ink[:, x] > 0.4
    middle = [r for r in range(max(0, start - 2), min(rows, start + 3)) if column[r]]
    if not middle:
        return None
    gaps = np.flatnonzero(~column)
    before, after = gaps[gaps < middle[0]], gaps[gaps > middle[0]]
    top = float(before[-1] + 1) if len(before) else 0.0
    bottom = float(after[0]) if len(after) else float(rows)
    return Stroke(x + 0.5, top, bottom, 1.0)
