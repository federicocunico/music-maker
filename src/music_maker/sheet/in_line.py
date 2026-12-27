"""Whether the staves of a system agree about when their notes start: what sounds together stands in line.

    apart(staves, space)     which staves of one bar do not agree with the others
    disagree(one, other, space)   how often two of them do not

The lengths of a staff can add up and still be wrong, when a rest or the number of a tuplet was given to
another staff. Its notes then start at other times than those that stand over or under them.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import product

# Two beats this near, in spaces, are in line, and one that is this much farther right starts later. Between
# the two are heads that were moved aside to leave room for others.
IN_LINE, LATER = 0.25, 1.7
# Starts that differ by less, in twelfths of a quarter, are one: they were rounded.
SAME_TIME = 0.01

# Where a beat stands, and when it starts.
Moment = tuple[float, float]


def moments_of(bar: dict | None) -> list[Moment]:
    """Where the notes of a bar in notes.json stand and when they start. Grace notes lie before their beat,
    and where a rest stands says little."""
    voices = bar["voices"] if bar and not bar.get("estimated") else ()
    return [
        (beat["x"], float(beat["start"]))
        for voice in voices
        for beat in voice
        if beat["notes"] and not beat.get("grace")
    ]


def disagree(one: Iterable[Moment], other: Iterable[Moment], space: float) -> int:
    """How many pairs of beats of two staves are in line and start apart, or start in the wrong order."""
    count = 0
    for (x, start), (x_other, start_other) in product(one, other):
        right, later = (x_other - x) / space, start_other - start
        if abs(right) < IN_LINE:
            count += abs(later) > SAME_TIME
        elif abs(right) > LATER:
            count += later * right < SAME_TIME * abs(right)
    return count


def apart(staves: Sequence[Sequence[Moment]], space: float) -> list[int]:
    """The staves that do not agree with others. When one alone contradicts all the rest, only that one."""
    pairs = {
        (i, k)
        for i, one in enumerate(staves)
        for k, other in enumerate(staves[:i])
        if disagree(one, other, space)
    }
    found = sorted({i for pair in pairs for i in pair})
    alone = [i for i in found if len(found) > 2 and all(i in pair for pair in pairs)]
    return alone[:1] if len(alone) == 1 else found
