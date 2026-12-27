"""Find the lines of the staves in a picture: thin, long, level, and at equal distances.

    rows_of(dark, scale)   the staves, from the top

Everything else on the page is measured by them, so this is also where a picture is refused: one
without staves, too small, tilted, or a photo. ``scale`` is how many pixels a point has.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from scipy import ndimage

from ..lines import LARGEST, SHORTEST
from ..page import NO_STAFF
from .pixels import NoStaff, Refused, painted, runs, stretches

# With fewer pixels from line to line the signs are blots.
LEAST = 8.0
# In points: how close the lines of a staff may be at all.
CLOSEST = 3.0
# In points: the thickest line of a staff, and how long a stretch between two notes must be to be seen.
THICKEST, STRETCH = 1.9, 3.2
# How much of the lines is dark at least. In a tab they may be left out around the numbers.
INKED, INKED_TAB = 0.7, 0.35
# The widest hole from top to bottom, in line distances. A full chord makes a wider one in a tab, but only
# now and then; between the diagrams of chords there are many.
HOLE, HOLE_TAB, OFTEN = 0.35, 1.6, 0.1
# By how many pixels the lines may rise from the left third of the page to the right one.
TILTED = 2
# A tab has its lines this much further apart than a staff, and nothing between.
WIDER = 1.22
# How long the lines of a staff are at least that the edge of the picture cuts, in line distances.
PART = 8


@dataclass(frozen=True)
class Line:
    y: float
    x0: int
    x1: int
    seen: float  # how much of it lies open


@dataclass(frozen=True)
class Rows:
    """The lines of one staff, in pixels. ``tab`` is a guess, as five lines may be either."""

    ys: tuple[float, ...]
    x0: float
    x1: float
    tab: bool = False

    @property
    def gap(self) -> float:
        return (self.ys[-1] - self.ys[0]) / (len(self.ys) - 1)

    @property
    def top(self) -> float:
        return self.ys[0]

    @property
    def bottom(self) -> float:
        return self.ys[-1]

    @property
    def middle(self) -> float:
        return (self.ys[0] + self.ys[-1]) / 2

    def away(self, y: float) -> float:
        """How far a place is over or under the staff, in pixels; 0 on it."""
        return max(self.top - y, y - self.bottom, 0)

    def spans(self, x: float, near: float) -> bool:
        return self.x0 - near < x < self.x1 + near


def rows_of(dark: np.ndarray, scale: float) -> list[Rows]:
    """The staves of a page. Raises Refused when nothing can be read from it."""
    thin = thin_ink(dark, scale)
    if tilt(thin) >= TILTED:
        raise Refused(
            "The page in this picture is tilted, as on a scan or a photo. Only a clean export can be read."
        )
    staves = [
        part for ladder in ladders(lines_of(dark, thin, scale), scale) for part in parts(dark, ladder, scale)
    ]
    staves = [s for s in staves if not any(covers(o, s) for o in staves if o is not s)]
    if not staves:
        raise NoStaff(NO_STAFF)
    space = min((s.gap for s in staves if len(s.ys) == 5), default=0)
    # Closer than those of a staff are only the lines of large letters, and as close, but not five, the
    # short lines of low notes.
    odd = [
        s
        for s in staves
        if len(s.ys) != 5 and s.gap < (1.1 if inked(dark, s, scale) < INKED else 0.8) * space
    ]
    staves = [replace(s, tab=len(s.ys) != 5 or s.gap > WIDER * space) for s in staves if s not in odd]
    return sorted(staves, key=lambda s: (s.top, s.x0))


def without_cut(
    dark: np.ndarray, staves: Sequence[Rows], scale: float, margin: int
) -> tuple[list[Rows], list[str]]:
    """The staves that are whole, and what to say where the edge of the picture runs through one, which is
    taken from the picture."""
    high = len(dark)

    def is_cut(staff: Rows) -> bool:
        """It is there, but with fewer lines than others that are as large."""
        edge = min(staff.top - margin, high - margin - staff.bottom)
        return edge < staff.gap and any(is_like(o, staff) and len(o.ys) > len(staff.ys) for o in staves)

    whole = [staff for staff in staves if not is_cut(staff)]
    deep = [margin + int((len(staff.ys) - 1) * staff.gap) for staff in staves]
    edges = {"upper": [(margin, d) for d in deep], "lower": [(high - d, high - margin) for d in deep]}
    for where, places in edges.items():
        lost = [s for s in staves if s not in whole and (s.top < high / 2) == (where == "upper")]
        for staff in lost:
            dark[
                slice(0, int(staff.bottom + staff.gap))
                if where == "upper"
                else slice(int(staff.top - staff.gap), None)
            ] = 0
        if lost or any(is_part(dark, p, s, staves, scale) for p, s in zip(places, staves, strict=True)):
            text = f"A staff is cut off at the {where} edge of this picture, so its music is missing."
            return whole, [text]
    return whole, []


def is_like(one: Rows, other: Rows) -> bool:
    return abs(one.gap / other.gap - 1) < 0.05


def is_part(
    dark: np.ndarray, near: tuple[int, int], like: Rows, staves: Sequence[Rows], scale: float
) -> bool:
    """Are there two or three lines of a staff like this one here, and no staff?"""
    first, last = near
    if first < 0 or last - first < like.gap or any(s.top < last and s.bottom > first for s in staves):
        return False
    strip = dark[first:last]
    lines = [
        line
        for line in lines_of(strip, thin_ink(strip, scale), scale)
        if line.seen > 0.5 and line.x1 - line.x0 > PART * like.gap
    ]
    return any(
        abs(b.y - a.y - like.gap) < 0.06 * like.gap + 0.5 and together(a, b, scale)
        for a, b in zip(lines, lines[1:], strict=False)
    )


def thin_ink(dark: np.ndarray, scale: float) -> np.ndarray:
    """Only what is thin from top to bottom, and goes on to the side."""
    seen = dark > 0.2
    column, start, stop = runs(seen)
    thin = stop - start <= THICKEST * scale + 1
    kept = painted(dark.shape, column[thin], start[thin], stop[thin])
    wide = max(5, round(STRETCH * scale)) | 1
    return ndimage.binary_opening(kept, np.ones((1, wide), bool))


def lines_of(dark: np.ndarray, thin: np.ndarray, scale: float) -> list[Line]:
    """The rows of the picture on which most thin ink lies, each once."""
    dark_in_row = thin.sum(1)
    high = len(dark_in_row)
    apart = max(2, round(0.35 * LEAST))
    around = max(1, round(THICKEST * scale / 2))
    taken = np.zeros(high, bool)
    lines = []
    for y in np.argsort(-dark_in_row, kind="stable").tolist():
        if dark_in_row[y] < 0.4 * SHORTEST * scale:
            break
        if taken[y]:
            continue
        taken[max(0, y - apart) : y + apart + 1] = True
        first, last = max(0, y - around - 1), min(high, y + around + 2)
        columns = np.flatnonzero(thin[max(0, y - 1) : y + 2].any(0))
        # Most of its places show the line alone; what stands on it elsewhere must not move it.
        ink = np.median((dark[first:last] * thin[first:last])[:, columns], 1)
        middle = (
            float(((np.arange(first, last) + 0.5) * ink).sum() / max(ink.sum(), 1e-6))
            if ink.any()
            else y + 0.5
        )
        lines.append(Line(middle, *followed(dark[int(middle)], columns), len(columns) / np.ptp(columns)))
    return sorted(lines, key=lambda line: line.y)


def followed(row: np.ndarray, columns: np.ndarray) -> tuple[int, int]:
    """From the first to the last of the open places, and on under the signs that cover an end."""
    gaps = np.flatnonzero(row <= 0.15)
    before, after = gaps[gaps < columns[0]], gaps[gaps > columns[-1]]
    return int(before[-1]) + 1 if len(before) else 0, int(after[0]) if len(after) else len(row)


def ladders(lines: Sequence[Line], scale: float) -> list[Rows]:
    """Four or more lines at equal distances that begin or end together."""
    left = list(lines)
    found = []
    while left:
        steps = ladder(left, scale)
        if len(steps) >= 4:
            count = np.arange(len(steps))
            # The places of the lines are known better together than one by one.
            slope, start = np.polyfit(count, [line.y for line in steps], 1)
            open_lines = [line for line in steps if line.seen]
            x0 = sorted(line.x0 for line in open_lines)[1]
            x1 = sorted(line.x1 for line in open_lines)[-2]
            found.append(Rows(tuple((start + slope * count).tolist()), x0, x1))
            left = [line for line in left if line not in steps]
        else:
            left.pop(0)
    return found


def ladder(lines: Sequence[Line], scale: float) -> list[Line]:
    """The longest row of lines under the first one, itself included."""
    top = lines[0]
    beside = [line for line in lines if together(top, line, scale)]
    best = [top]
    for second in beside[1:5]:
        gap = second.y - top.y
        if not (closest(scale) < gap < LARGEST * scale and top.x1 - top.x0 > 6 * gap):
            continue
        steps = climb(beside, top, second, gap)
        if len(steps) > len(best):
            best = steps
        if len(best) >= 4:
            break  # with every second line left out there would be a ladder as well
    return best


def closest(scale: float) -> float:
    """The least distance of two lines, in pixels. It is less than can be read, so that this can be told."""
    return float(np.clip(CLOSEST * scale, 3, LEAST / 1.6))


def climb(lines: Sequence[Line], top: Line, second: Line, gap: float) -> list[Line]:
    """From line to line in even steps. The more there are, the better is known where the next one is."""
    steps = [top, second]
    near = 0.05 * gap + 1
    while len(steps) < 9:
        gap = (steps[-1].y - top.y) / (len(steps) - 1)
        after = top.y + len(steps) * gap
        nearest = min(lines, key=lambda line: abs(line.y - after))
        if abs(nearest.y - after) < near:
            steps.append(nearest)
            continue
        beyond = min(lines, key=lambda line: abs(line.y - after - gap))
        between = any(
            after - 0.75 * gap < line.y < beyond.y - 0.25 * gap and line.seen > 0.5 for line in lines
        )
        if len(steps) >= 5 or between or abs(beyond.y - after - gap) > near:
            break
        # Full chords can cover a line of a tab from end to end.
        steps += [Line(after, top.x0, top.x1, 0), beyond]
    return steps


def together(first: Line, other: Line, scale: float) -> bool:
    """A clef, a name or a row of numbers may hide one end of a line, not both."""
    ends = sorted((abs(first.x0 - other.x0), abs(first.x1 - other.x1)))
    return ends[0] < 2.2 * scale and ends[1] < 70 * scale


def parts(dark: np.ndarray, rows: Rows, scale: float) -> list[Rows]:
    """A staff has no empty column. Where there is one, two staves stand side by side, or a name."""
    first, last = max(0, int(rows.top - 0.1 * rows.gap)), int(rows.bottom + 0.1 * rows.gap) + 1
    # A clef can hide where all its lines begin.
    x0 = max(0, int(rows.x0 - 4 * rows.gap))
    ink = dark[first:last, x0 : int(rows.x1 + 4 * rows.gap) + 1].max(0) > 0.15
    five = len(rows.ys) == 5
    joined = closed(ink, HOLE * rows.gap)
    if not five:
        wide = closed(ink, HOLE_TAB * rows.gap)
        few = (wide & ~closed(ink, 0.7 * rows.gap)).sum() < OFTEN * wide.sum()
        joined = wide if few else joined
    found = []
    for start, stop in stretches(joined):
        if stop - start > max(SHORTEST * scale, 6 * rows.gap):
            part = ends(dark, replace(rows, x0=float(x0 + start), x1=float(x0 + stop)))
            enough = inked(dark, part, scale) > (INKED if five else INKED_TAB)
            if enough and part.x1 - part.x0 > SHORTEST * scale:
                found.append(part)
    return found


def closed(ink: np.ndarray, hole: float) -> np.ndarray:
    """A row of yes and no without the holes up to this size."""
    size = max(3, round(hole)) | 1
    return ndimage.binary_closing(np.pad(ink, size), np.ones(size))[size:-size]


def ends(dark: np.ndarray, rows: Rows) -> Rows:
    """Where the lines themselves begin and end. A brace or a bracket stands before them."""
    columns = slice(int(rows.x0), int(rows.x1))
    starts, stops = [], []
    for y in rows.ys:
        long = [s for s in stretches(dark[int(y), columns] > 0.15) if s[1] - s[0] > 1.5 * rows.gap]
        if long:
            starts.append(long[0][0])
            stops.append(long[-1][1])
    if len(starts) < 2:
        return rows
    # Numbers may stand at the end of some of them.
    return replace(
        rows, x0=float(int(rows.x0) + sorted(starts)[1]), x1=float(int(rows.x0) + sorted(stops)[-2])
    )


def inked(dark: np.ndarray, rows: Rows, scale: float) -> float:
    """How much of its lines is dark. Under a row of low chords the short lines leave holes."""
    around = max(1, round(THICKEST * scale / 2))
    columns = slice(int(rows.x0) + 1, int(rows.x1) - 1)
    shares = [
        (dark[max(0, int(y) - around) : int(y) + around + 1, columns].max(0) > 0.2).mean() for y in rows.ys
    ]
    return float(np.median(shares))


def covers(wide: Rows, small: Rows) -> bool:
    """Two staves never lie over each other: the smaller one is made of something else."""
    # The short lines under a row of low chords go on where the staff ends.
    near = 1.2 * wide.gap if abs(wide.gap - small.gap) < 0.08 * wide.gap else 0
    crossed = wide.top - near < small.bottom and small.top < wide.bottom + near
    beside = wide.x0 < small.x1 and small.x0 < wide.x1
    return crossed and beside and (wide.x1 - wide.x0, len(wide.ys)) > (small.x1 - small.x0, len(small.ys))


def tilt(thin: np.ndarray) -> int:
    """By how many pixels the lines rise or fall from the left third of the page to the right one."""
    third = thin.shape[1] // 3
    left, right = (thin[:, part].sum(1).astype(float) for part in (slice(0, third), slice(-third, None)))
    most = min(60, len(left) // 4)
    fits = [
        float((left[most : len(left) - most] * right[most + step : len(right) - most + step]).sum())
        for step in range(-most, most + 1)
    ]
    return abs(int(np.argmax(fits)) - most) if max(fits) > 0 else 0
