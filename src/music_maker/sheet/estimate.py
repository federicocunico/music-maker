"""Guess how long the notes of a tab without rhythm last, from the distances between its numbers.

Programs give a longer note more room, but less than in proportion. For each bar, the row of usual
lengths is sought that fills it and explains the distances best. It is a guess, and is marked as one.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction

from .lengths import QUARTER, ticks_of

# Whole numbers are quicker than fractions: a twelfth of a quarter note is four of these.
PARTS = 4
BEAT = PARTS * QUARTER

# Value, dots and tuplet of the usual lengths, and how unusual each is.
USUAL = {
    (1, 0, 0): 0.0,
    (2, 1, 0): 0.002,
    (2, 0, 0): 0.0,
    (4, 1, 0): 0.002,
    (4, 0, 0): 0.0,
    (8, 1, 0): 0.003,
    (8, 0, 0): 0.0,
    (16, 0, 0): 0.001,
    (4, 0, 3): 0.01,
    (8, 0, 3): 0.007,
}
# Used too where there are more notes than sixteenths in the bar.
SHORT = {(32, 0, 0): 0.02, (64, 0, 0): 0.04}
LENGTHS = {int(PARTS * ticks_of(*shape)): (shape, odd) for shape, odd in (USUAL | SHORT).items()}
SIXTEENTH = PARTS * 3
# A note off the beat that sounds over the next one is less usual.
OVER_THE_BEAT = 0.03
# The last distance goes to the bar line, which some programs put closer.
LAST = 0.35
# Widths of a quarter note that are tried, around the mean distance: up to four times as much or less.
STEPS = range(-9, 10)
STEP = math.log(2) / 4.5

Shape = tuple[int, int, int]  # value, dots, tuplet
State = tuple[float, tuple[Shape, ...]]  # what a row of lengths costs, and the row


def room(ticks: int) -> float:
    """How wide a note of this length is, against others: a constant and a logarithm, as in most programs."""
    return max(1 + 0.85 * math.log2(ticks / BEAT / 0.125), 0.5)


ROOM = {ticks: math.log(room(ticks)) for ticks in LENGTHS}


def guess(
    places: Sequence[float], end: float, full: Fraction, printed: Sequence[Shape | None] = ()
) -> list[Shape] | None:
    """The lengths of the notes that start at these places, in a bar that ends at ``end``.

    ``printed`` are those that are known, as for a rest: only a triplet has no sign of its own there.
    None when there is no way to fill the bar with them.
    """
    if not places:
        return None
    known = [shape[:2] if shape else None for shape in printed or [None] * len(places)]
    distances = [math.log(max(b - a, 0.1)) for a, b in zip(places, [*places[1:], end], strict=True)]
    length = int(PARTS * full)
    dense = len(places) * SIXTEENTH > length
    lengths = [t for t, (shape, _) in LENGTHS.items() if dense or shape in USUAL]
    usual = math.log((end - places[0]) / len(places))
    choices = [[t for t in lengths if own is None or LENGTHS[t][0][:2] == own] for own in known]
    found = [fill(distances, length, usual + step * STEP, choices) for step in STEPS]
    return min((f for f in found if f), key=lambda f: f[0], default=(0.0, None))[1]


def fill(
    distances: Sequence[float], full: int, quarter: float, choices: Sequence[Sequence[int]]
) -> State | None:
    """The row of lengths that fills the bar and fits best, when a quarter note is this wide.

    Widths are logarithms, because it is their proportion that counts.
    """
    reached: dict[int, State] = {0: (0.0, ())}
    for i, (distance, lengths) in enumerate(zip(distances, choices, strict=True)):
        last = i == len(distances) - 1
        cost_of = {
            t: (LAST if last else 1) * (distance - quarter - ROOM[t]) ** 2 + LENGTHS[t][1] for t in lengths
        }
        after: dict[int, State] = {}
        for at, (cost, row) in reached.items():
            for ticks in lengths:
                end = at + ticks
                if end > full or last != (end == full) or not may_start(at, ticks):
                    continue
                total = round(cost + cost_of[ticks] + over_beat(at, ticks), 9)
                if end not in after or total < after[end][0]:
                    after[end] = (total, (*row, LENGTHS[ticks][0]))
        reached = after
    return reached.get(full)


def may_start(at: int, ticks: int) -> bool:
    """A triplet begins on a beat and is finished before anything else follows."""
    inside = at % BEAT
    third = BEAT // 3
    if LENGTHS[ticks][0][2] == 3:
        return inside % third == 0 and inside + ticks <= BEAT
    return inside == 0 or inside % third != 0


def over_beat(at: int, ticks: int) -> float:
    inside = at % BEAT
    crosses = inside % (BEAT // 2) != 0 and inside + ticks > BEAT and ticks > SIXTEENTH
    return OVER_THE_BEAT if crosses else 0.0
