"""Ties and slurs: lines that bend to one side and are thickest in their middle.

    bows, others = find_bows(tracer, tracer.traces())

A second look finds the ties that hide behind lines, heads and numbers: they begin and end at two heads
of one height, so there it is enough to see that nothing speaks against a bow.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .traces import Trace, Tracer

# In staff spaces: how wide a bow is at least, and how high and how thick in its middle.
WIDE, HIGH, THICK = 1.1, 0.1, (0.11, 0.44)
# How high it may be against its width, and how far its ends may be from one height.
HIGHEST, LEVEL = 0.6, 0.35
# How far it may be from a smooth curve, besides a pixel.
SMOOTH = 0.06
# How much of its ink must belong to it alone, when it is short and when it is long.
ALONE, ALONE_LONG, LONG = 0.6, 0.2, 2.7
# The smallest hole between the end of one and the start of the next.
BETWEEN = 0.45


@dataclass(frozen=True)
class Bow:
    """A tie or slur. ``high`` is how far its middle is over (negative) or under the line between its ends."""

    x0: float
    y0: float
    x1: float
    y1: float
    high: float
    thick: float

    def at(self, x: np.ndarray) -> np.ndarray:
        """The height of its middle line, as a bow with two equal halves."""
        t = (x - self.x0) / max(self.x1 - self.x0, 1)
        return self.y0 + (self.y1 - self.y0) * t + 4 * self.high * t * (1 - t)


def find_bows(tracer: Tracer, traces: Sequence[Trace]) -> tuple[list[tuple[Bow, Trace]], list[Trace]]:
    """The bows among these lines, each with all of its line that is seen, and the lines that are none."""
    bows, others = [], []
    for trace in traces:
        found = bows_in(tracer, trace)
        bows += found
        if not found:
            others.append(trace)
    return bows, others


def bows_in(tracer: Tracer, trace: Trace) -> list[tuple[Bow, Trace]]:
    """One bow, or several in a row: a tie may begin where another one ends, both hidden by the head."""
    whole, touched = tracer.filled(tracer.extended(trace))
    share = ALONE_LONG if whole.wide > LONG * tracer.space else ALONE
    if whole.thick.sum() > share * tracer.ink_of(touched) and (bow := bow_of(tracer, whole)):
        return [(bow, whole)]
    holes = np.diff(trace.x)
    for cut in np.argsort(-holes)[:3]:
        if holes[cut] > BETWEEN * tracer.space:
            sides = slice(None, cut + 1), slice(cut + 1, None)
            parts = [Trace(trace.x[side], trace.y[side], trace.thick[side]) for side in sides]
            if found := [bow for part in parts for bow in bows_in(tracer, part)]:
                return found
    return []


def bow_of(tracer: Tracer, trace: Trace) -> Bow | None:
    """This line as a bow, when it has the shape of one."""
    space = tracer.space
    x, y, wide = trace.x, trace.y, trace.wide
    if wide < WIDE * space or abs(y[-1] - y[0]) > LEVEL * wide:
        return None
    t = (x - x[0]) / wide
    high = y - (y[0] + (y[-1] - y[0]) * t)
    middle = (t > 0.3) & (t < 0.7)
    if not middle.any():  # it lies along a line of the staff
        middle = (t > 0.15) & (t < 0.85)
        if not middle.any():
            return None
    top = float(high[np.argmax(np.abs(high))])
    side = np.sign(top)
    if not max(HIGH * space, 0.012 * wide) < abs(top) < HIGHEST * wide:
        return None
    # It bends to one side only, and stays near its top in the middle.
    if (high * side).min() < -0.055 * space or np.abs(high[middle]).mean() < 0.6 * abs(top):
        return None
    curve = np.polyfit(t, high, 4)
    left, right = (float(np.polyval(curve, v)) for v in (0.25, 0.75))
    if np.abs(np.polyval(curve, t) - high).max() > SMOOTH * space + 1:
        return None
    if has_corner(t * wide, high):
        return None
    if abs(left - right) > 0.35 * abs(top) + 0.033 * space:
        return None
    thick = tracer.thickness(Trace(x[middle], y[middle], trace.thick[middle]))
    if thick is None:  # a line of the staff hides one side of it
        thick = float(np.median(trace.thick[middle]))
    elif not THICK[0] * space < thick < THICK[1] * space:
        return None
    return Bow(float(x[0]) - 0.5, float(y[0]), float(x[-1]) + 0.5, float(y[-1]), top, thick)


def has_corner(x: np.ndarray, y: np.ndarray) -> bool:
    """Do two straight lines fit better than one bend? Then the bar of a guitar goes down and up here."""
    top = int(np.argmax(np.abs(y)))
    if not 3 < top < len(x) - 4:
        return False
    sides = [(x[part], y[part]) for part in (slice(None, top + 1), slice(top, None))]
    off = np.concatenate([np.polyval(np.polyfit(a, b, 1), a) - b for a, b in sides])
    bend = np.polyval(np.polyfit(x, y, 2), x) - y
    return float(np.sqrt((off**2).mean())) < 0.5 * float(np.sqrt((bend**2).mean()))
